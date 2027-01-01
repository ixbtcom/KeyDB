#!/usr/bin/env python3
"""No write is applied twice after a restart in an active-replica mesh.

Every write reaches a node directly and through the other node. The second copy
is dropped by a per-origin timestamp that was kept only in memory, so a node
that stopped between the two applied INCR, RPUSH and LPOP again after its restart.
Its own writes came back as well: the UUID of a node is new after every start.

The link from b to a has a delay of one second, so a always stops between.

  clean      a stops with SHUTDOWN: nothing twice, nothing missing
  kill       kill -9 with an older RDB: what a had and lost must be applied again

Usage: repro_restart_duplicates.py --server BIN [--old-server BIN] [--only CASE]
--old-server also checks that an older version loads the RDB of the new one.
Exit code 0 = pass, 1 = regression.
"""

import argparse
import os
import shutil
import signal
import sys
import tempfile
import time

from repro_restart_backlog_psync import Node, SlowLink, expect, wait_for

N = 100
JOBS = 1000


def write(node, prefix, count=N):
    for i in range(count):
        node.call("incr", prefix + ":counter")
        node.call("rpush", prefix + ":list", i)
        node.call("lpop", prefix + ":jobs")


def values(node, prefix):
    """How many times INCR, RPUSH and LPOP were applied; LPOP twice loses a job."""
    return (int(node.call("get", prefix + ":counter") or 0), node.call("llen", prefix + ":list"),
            JOBS - node.call("llen", prefix + ":jobs"))


def mesh(server, workdir):
    a, b, c = nodes = [Node(server, workdir, n) for n in "abc"]
    links = {(n.name, m.name): SlowLink(m.port, 1.0 if (n, m) == (a, b) else 0)
             for n in nodes for m in nodes if n is not m}
    for n in nodes:
        n.write_conf([link.port for (x, _), link in links.items() if x == n.name])
        n.start()
    wait_for("the mesh", lambda: all(n.links() == (2, 2) for n in nodes), 60)
    for prefix in ("own", "peer"):
        a.call("rpush", prefix + ":jobs", *range(JOBS))
    time.sleep(2.5)
    return nodes


def check(nodes, want):
    def same():
        return all(values(n, p) == (w,) * 3 for n in nodes for p, w in want.items())
    try:
        wait_for("equal values", same, 12)
    except AssertionError:
        raise AssertionError("; ".join("%s on %s: INCR, RPUSH, LPOP %s instead of %d" % (p, n.name, values(n, p), w)
                                       for n in nodes for p, w in want.items() if values(n, p) != (w,) * 3))
    time.sleep(1.5)  # nothing may come later
    expect(same(), "a write was applied twice after all")


def case_clean(server, workdir):
    nodes = a, b, c = mesh(server, workdir)
    try:
        write(a, "own")
        write(c, "peer")
        wait_for("the direct link", lambda: values(a, "peer") == (N,) * 3, 0.8)
        a.stop()
        a.start()
        wait_for("the mesh", lambda: all(n.links() == (2, 2) for n in nodes), 60)
        check(nodes, {"own": N, "peer": N})
        expect(all(n.info()["sync_full"] == "0" for n in [a]), "a full copy hides the result")
    finally:
        for n in nodes:
            n.stop(signal.SIGKILL)


def case_kill(server, workdir):
    nodes = a, b, c = mesh(server, workdir)
    try:
        write(a, "own")
        write(c, "peer")
        a.call("save")
        write(a, "own", 50)
        write(c, "peer", 50)
        wait_for("the direct link", lambda: values(a, "peer") == (N + 50,) * 3, 0.8)
        a.stop(signal.SIGKILL)
        a.start()
        wait_for("the mesh", lambda: all(n.links() == (2, 2) for n in nodes), 60)
        check(nodes, {"own": N + 50, "peer": N + 50})
    finally:
        for n in nodes:
            n.stop(signal.SIGKILL)


def case_old_version(server, old_server, workdir):
    a, b, c = mesh(server, workdir)
    write(c, "peer")
    wait_for("the direct link", lambda: values(a, "peer") == (N,) * 3, 5)
    for n in (b, c, a):
        n.stop()
    with open(a.rdb, "rb") as f:
        expect(b"repl-replay-marks" in f.read(4096), "no marks in the RDB")
    a.server = old_server
    try:
        a.start()
        expect(values(a, "peer") == (N,) * 3, "the old version did not load the data")
    finally:
        a.stop(signal.SIGKILL)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", required=True)
    ap.add_argument("--old-server", action="append", default=[])
    ap.add_argument("--only")
    args = ap.parse_args()
    server = os.path.abspath(args.server)
    cases = {"clean": lambda w: case_clean(server, w), "kill": lambda w: case_kill(server, w)}
    for old in args.old_server:
        cases["loads-in-" + os.path.abspath(old).split("/")[-4]] = \
            lambda w, o=os.path.abspath(old): case_old_version(server, o, w)
    failed = False
    for name, case in cases.items():
        if args.only and name != args.only:
            continue
        workdir = tempfile.mkdtemp(prefix="keydb-dup-")
        try:
            case(workdir)
            print("PASS  " + name, flush=True)
        except (AssertionError, RuntimeError, OSError) as e:
            failed = True
            print("FAIL  %s: %s" % (name, e), flush=True)
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
    print("RESULT: " + ("FAIL" if failed else "PASS"))
    return failed


if __name__ == "__main__":
    sys.exit(main())
