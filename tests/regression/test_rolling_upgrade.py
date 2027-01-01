#!/usr/bin/env python3
"""Rolling upgrade of a three-node active-replica multi-master ring under write load.

Starts a ring with the given old binaries, then restarts the nodes one by one
with the new binary and reports, for every step, how many full copies each node
served. Every step is a clean restart, a pause until the counters are quiet,
and a drop of the links between the restarted node and its peers (--drop all)
or only one of them (--drop pair). At the end all keys and all stream IDs must
be the same on every node, nothing acknowledged may be lost, and once the whole
ring runs the new version another round of restarts must need no full copy.

--shared adds a stream, a list, a hash and a zset that all three nodes write at
the same time. A full copy replaces or keeps a key as a whole, it never merges
the elements. --idle N runs the same load without any restart: concurrent XADD
to one stream from several masters loses entries by itself, this shows how many.
--force-full makes the peers take a full copy after every link drop, whatever
the versions: what a long outage or a kill -9 costs.
The stream is therefore printed but does not fail the test.

Full copies during a rolling upgrade from 6.3.6 or newer must be zero (6.3.6+
remembers the new replication ID from +CONTINUE <id>). The transitional
6.3.5 -> 6.3.6 empty full-resync workaround was removed after 6.3.6.

A full copy under write load loses replicated writes, keys and stream entries
alike, in every version (PATCHES.md, backlog item 7):
  - a loading node rejects what its other master sends at that moment
    ("-LOADING ... Command didn't execute") and never asks for it again;
  - a node drops every write older than the newest one it has seen from the same
    origin, and a peer that has just loaded a copy forwards only newer ones.
These two settings on every node avoid both; one of them is not enough:
  --conf 'allow-write-during-load yes' --conf 'multi-master-no-forward yes'
--report-only prints the differences of a run without them instead of failing.

The first node is behind a slow link, as in production.

Usage: test_rolling_upgrade.py --new-server BIN \\
           --node node1=BIN636 --node node2=BIN636 --node node3=BIN636 \\
           [--order ct106,ct178,ct133] [--keys 20000] [--shared]
           [--drop none|all|pair] [--drop-seconds 0.3] [--idle SECONDS] [--force-full]
           [--far-delay 40] [--near-delay 0] [--write-pause 1]
           [--conf 'SETTING VALUE']... [--pause] [--restarts N] [--max-full N] [--no-duplicates] [--report-only]
Exit code 0 = pass, 1 = regression.
"""

import argparse
import os
import shutil
import signal
import sys
import tempfile
import time

from repro_restart_backlog_psync import (
    Conn, Node, SlowLink, Writers, check_shared, check_streams, expect, wait_for)

# INFO learns the offset of a replica once a second, and this load writes over
# 1 MB/s. Far above that, and still far below the 128 MB of the backlog.
MAX_LAG = 16 << 20
LIMITS = ("repl-backlog-size 128mb", "client-output-buffer-limit replica 2gb 2gb 600")


def pipeline(node, commands, batch=2000):
    conn, out = Conn(node.port, timeout=60), []
    try:
        for i in range(0, len(commands), batch):
            part = commands[i:i + batch]
            conn.sock.sendall(b"".join(
                b"*%d\r\n" % len(c) + b"".join(b"$%d\r\n%s\r\n" % (len(a), a) for a in c)
                for c in part))
            out += [conn.read() for _ in part]
    finally:
        conn.close()
    return out


def all_keys(node):
    conn, cursor, keys = Conn(node.port, timeout=60), b"0", []
    try:
        while True:
            cursor, part = conn.cmd("scan", cursor, "count", 5000)
            keys += part
            if cursor == b"0":
                return sorted(set(keys))
    finally:
        conn.close()


def strings(node):
    keys = [k for k in all_keys(node) if not k.startswith((b"s:", b"shared:", b"count:"))]
    return dict(zip(keys, pipeline(node, [(b"get", k) for k in keys])))


class Ring:
    def __init__(self, nodes, far=0.04, near=0.0):
        """Every link goes through a proxy; those to the first node are slow."""
        self.nodes, self.seen = nodes, {}
        self.links = {(n.name, m.name): SlowLink(m.port, far if nodes[0] in (n, m) else near)
                      for n in nodes for m in nodes if n is not m}

    def masters_of(self, node):
        return [link.port for (n, _), link in self.links.items() if n == node.name]

    def cut(self, node, peers, seconds, force_full):
        for (a, b), link in self.links.items():
            if node.name in (a, b) and (a in peers or b in peers):
                link.cut(seconds)
        if force_full:
            node.call("debug", "change-repl-id")
        time.sleep(seconds)

    def counters(self):
        """name -> (sync_full, sync_partial_ok), or None while the ring is not in sync.

        A loaded full copy is sent on to the other replicas, which is more than
        the backlog holds. A node restarted before it has read that stream needs
        one more full copy, so the lag counts, not only the links.
        """
        out, self.state = {}, "a node does not answer"
        for n in self.nodes:
            if n.links() != (2, 2):
                self.state = "%s: masters up, replicas online: %s" % (n.name, n.links())
                return None
            i = n.info()
            end = int(i["master_repl_offset"])
            read = [int(v.split("offset=")[1].split(",")[0])
                    for k, v in i.items() if k.startswith("slave") and "offset=" in v]
            if len(read) != 2 or end - min(read) > MAX_LAG:
                self.state = "%s: at %d, its replicas have read %s" % (n.name, end, read)
                return None
            out[n.name] = (int(i["sync_full"]), int(i["sync_partial_ok"]))
        self.state = "in sync, but not for long enough"
        return out

    def refusals(self):
        """Why partial resyncs were refused since the last call."""
        for n in self.nodes:
            with open(n.log, errors="replace") as f:
                f.seek(self.seen.get(n.name, 0))
                text = f.read()
                self.seen[n.name] = f.tell()
            for line in text.splitlines():
                if "Partial resynchronization not accepted" in line or "Unable to partial resync" in line:
                    print("    %s: %s" % (n.name, line.split(" ", 6)[-1][:230]))

    def settle(self, what, quiet=3.0, timeout=180.0):
        """In sync, and no node has served a new copy for a while."""
        end, last, since = time.time() + timeout, None, time.time()
        while time.time() < end:
            try:
                now = self.counters()
            except (OSError, RuntimeError, KeyError):
                now = None
            if now is None or now != last:
                last, since = now, time.time()
            elif time.time() - since >= quiet:
                return now
            time.sleep(0.2)
        raise AssertionError("%s: the ring did not settle in %d s; %s" % (what, timeout, self.state))


def delta(before, after, restarted=None):
    """name -> (full, partial) served; the counters of a restarted node began at 0."""
    zero = (0, 0)
    return {n: tuple(a - b for a, b in zip(after[n], zero if n == restarted else before[n]))
            for n in after}


def show(d):
    return ", ".join("%s %d full / %d partial" % (n, f, p) for n, (f, p) in d.items())


def step(ring, node, label, peers, seconds, force_full=False, pause=False):
    before = ring.counters()
    t = time.time()
    if pause:
        # Not WRITE: a write that a peer sends during that pause aborts the server.
        node.call("client", "pause", 20000, "all")
        time.sleep(0.5)
    node.stop()
    node.start()
    after = ring.settle("restart of " + node.name)
    restart = delta(before, after, node.name)
    print("%s: restart, settled in %.0f s: served %s" % (label, time.time() - t, show(restart)), flush=True)
    ring.refusals()
    full = sum(f for f, _ in restart.values())
    if peers:
        ring.cut(node, peers, seconds, force_full)
        served = delta(after, ring.settle("link drop on " + node.name))
        print("%s: %.1f s without %s: served %s" % (label, seconds, "+".join(peers), show(served)), flush=True)
        ring.refusals()
        full += sum(f for f, _ in served.values())
    return full


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--new-server", required=True)
    ap.add_argument("--node", action="append", required=True, metavar="NAME=SERVER")
    ap.add_argument("--order", help="comma-separated node names, default: as given")
    ap.add_argument("--keys", type=int, default=20000, help="keys loaded before the upgrade")
    ap.add_argument("--value-size", type=int, default=300)
    ap.add_argument("--drop", choices=("none", "all", "pair"), default="all",
                    help="links of the restarted node to drop after each step")
    ap.add_argument("--drop-seconds", type=float, default=0.3)
    ap.add_argument("--shared", action="store_true", help="also write keys shared by all nodes")
    ap.add_argument("--force-full", action="store_true", help="a full copy after every link drop")
    ap.add_argument("--idle", type=float, help="no upgrade, only the load for this many seconds")
    ap.add_argument("--far-delay", type=float, default=40, help="one-way ms to and from the first node")
    ap.add_argument("--near-delay", type=float, default=0, help="one-way ms between the other two")
    ap.add_argument("--write-pause", type=float, default=1, help="ms between the rounds of a writer")
    ap.add_argument("--conf", action="append", default=[], help="an extra config line for every node")
    ap.add_argument("--pause", action="store_true", help="CLIENT PAUSE ALL half a second before every stop")
    ap.add_argument("--restarts", type=int, default=1, help="restarts of a node while old versions remain")
    ap.add_argument("--max-full", type=int, help="fail if the upgrade itself needs more full copies")
    ap.add_argument("--no-duplicates", action="store_true", help="fail if a write was applied twice")
    ap.add_argument("--report-only", action="store_true", help="exit 0 even if the data differs")
    args = ap.parse_args()

    specs = [s.split("=", 1) for s in args.node]
    expect(len(specs) == 3, "three --node options are needed")
    order = args.order.split(",") if args.order else [n for n, _ in specs]
    expect(sorted(order) == sorted(n for n, _ in specs), "--order must name every node once")

    workdir = tempfile.mkdtemp(prefix="keydb-upgrade-")
    nodes = [Node(os.path.abspath(s), workdir, n) for n, s in specs]
    by_name = {n.name: n for n in nodes}
    ring = Ring(nodes, args.far_delay / 1000, args.near_delay / 1000)
    writers = Writers(nodes, args.shared, args.write_pause / 1000)
    try:
        for n in nodes:
            n.write_conf(ring.masters_of(n), LIMITS + tuple(args.conf))
        nodes[0].start()
        value = b"x" * args.value_size
        pipeline(nodes[0], [(b"set", b"seed:%d" % i, b"%d:" % i + value) for i in range(args.keys)])
        for n in nodes[1:]:
            n.start()
        ring.settle("the initial ring")
        for n in nodes:
            wait_for("the data set on " + n.name, lambda: n.call("dbsize") == args.keys, 60)
        writers.start()
        ring.settle("the ring under load")
        begin = {n.name: os.path.getsize(n.log) for n in nodes}
        ring.seen = dict(begin)

        def peers(name):
            others = order[order.index(name) + 1:] + order[:order.index(name)]
            return {"none": [], "all": others, "pair": others[:1]}[args.drop]

        extra = full = 0
        if args.idle:
            time.sleep(args.idle)
        else:
            for i, name in enumerate(order, 1):
                by_name[name].server = os.path.abspath(args.new_server)
                for n in range(args.restarts):
                    full += step(ring, by_name[name], "step %d, %s -> new%s" % (i, name, ", again" if n else ""),
                                 peers(name), args.drop_seconds, args.force_full, args.pause)
            extra = sum(step(ring, by_name[name], "all new, %s again" % name, peers(name), args.drop_seconds,
                             pause=args.pause)
                        for name in order if not args.force_full)

        writers.stop()
        for n in nodes:
            with open(n.log, errors="replace") as f:
                f.seek(begin[n.name])  # the first full copies of the ring do not count
                rejected = f.read().count("Command didn't execute")
            print("%s: %d replicated writes rejected while loading" % (n.name, rejected))
        failures = check_streams(nodes, writers.acked, 20)
        if args.shared:
            for key, lost in check_shared(nodes, writers.shared).items():
                if key != "shared:stream":  # loses entries without any full copy
                    failures += ["%s: %s lacks %d" % (key, n, len(v)) for n, v in lost.items() if v]
        for n in nodes:
            # every counter has one writer, so more than it confirmed means applied twice
            extra_incr = {name: int(n.call("get", "count:" + name)) - acked
                          for name, acked in writers.counted.items()}
            print("INCR on %s, applied minus confirmed: %s" % (
                n.name, ", ".join("%s %+d" % e for e in extra_incr.items())))
            if args.no_duplicates and any(extra_incr.values()):
                failures.append("%s: INCR %s" % (n.name, extra_incr))
        data = [strings(n) for n in nodes]
        diff = {k for d in data[1:] for k in d.keys() | data[0].keys() if d.get(k) != data[0].get(k)}
        print("keys: %s on the nodes, %d differ" % ([len(d) for d in data], len(diff)))
        if diff:
            print("  missing: " + ", ".join("%s %d" % (n.name, sum(k not in d for k in diff))
                                            for n, d in zip(nodes, data)))
            failures.append("%d values differ: %s" % (len(diff), sorted(diff)[:5]))
        expect(all(data[0].get(b"seed:%d" % i) == b"%d:" % i + value for i in range(args.keys)),
               "a loaded key is lost or damaged")
        for n in nodes:
            with open(n.log, errors="replace") as f:
                text = f.read()
            expect("ASSERTION FAILED" not in text, n.name + ": ASSERTION FAILED")
            expect("output buffer" not in text, n.name + ": a replica was dropped by the buffer limit")
        expect(extra == 0, "%d full copies although every node runs the new version" % extra)
        expect(args.max_full is None or full <= args.max_full,
               "%d full copies during the upgrade, %s allowed" % (full, args.max_full))
        expect(args.report_only or not failures, "; ".join(failures))
        print("RESULT: " + ("DATA DIFFERS (report only)" if failures else "PASS"))
        return 0
    except (AssertionError, RuntimeError, OSError) as e:
        for n in nodes:
            print("--- %s\n%s" % (n.name, n.tail(15)))
        print("RESULT: FAIL: %s" % e)
        return 1
    finally:
        writers.stop()
        for n in nodes:
            n.stop(signal.SIGKILL)
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
