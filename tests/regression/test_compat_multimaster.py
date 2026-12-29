#!/usr/bin/env python3
"""Mixed-version compatibility test for a 3-node active-replica multi-master ring.

Verifies rolling-upgrade and rollback compatibility between an older KeyDB
binary (e.g. 6.3.4) and a newer KeyDB binary (e.g. 6.3.6):
  1. 3-node full-mesh active-replica multi-master ring (node A = old,
     nodes B & C = new, server-threads 2):
     - Full sync old -> new (keys with TTL, plain keys, hashes, lists, zsets,
       streams + consumer groups).
     - Live multi-master writes from both new and old nodes converge everywhere.
     - Full sync new -> old (restart old node empty and sync from new peers).
     - Exact expire counter consistency (INFO keyspace expires == actual PTTL)
       and clean BGSAVE on every node.
  2. Bidirectional dump.rdb cross-loading:
     - Load dump.rdb produced by old binary into new binary (upgrade path).
     - Load dump.rdb produced by new binary into old binary (rollback path).
  3. Streams with consumer groups and XREADGROUP BLOCK under load with client
     disconnects on the mixed 3-node ring:
     - Concurrent XADD + XREADGROUP BLOCK early wakeups + mid-block disconnects
       on both old and new nodes.
     - Verify clients_in_timeout_table == 0, blocked_clients == 0, all nodes
       responsive, no ASSERTION FAILED, no defensive timeout-table fallback.

Usage:
  tests/regression/test_compat_multimaster.py \
      --old-server /path/to/keydb-6.3.4 \
      --new-server /path/to/keydb-6.3.6 [--mid-server /path/to/keydb-6.3.5]

With --mid-server node C runs that binary: three versions in one ring, as in
the middle of a rolling upgrade.
"""

import argparse
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time


class Resp:
    def __init__(self, port, timeout=10.0):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.f = self.sock.makefile("rb")
        self.port = port

    def send_cmd(self, *args):
        out = [b"*%d\r\n" % len(args)]
        for arg in args:
            if not isinstance(arg, bytes):
                arg = str(arg).encode()
            out.append(b"$%d\r\n" % len(arg))
            out.append(arg)
            out.append(b"\r\n")
        self.sock.sendall(b"".join(out))

    def cmd(self, *args):
        self.send_cmd(*args)
        return self.read()

    def read(self):
        line = self.f.readline()
        if not line:
            raise RuntimeError("connection closed")
        kind, rest = line[:1], line[1:-2]
        if kind == b"+":
            return rest.decode()
        if kind == b"-":
            raise RuntimeError(rest.decode())
        if kind == b":":
            return int(rest)
        if kind == b"$":
            n = int(rest)
            if n == -1:
                return None
            return self.f.read(n + 2)[:-2]
        if kind == b"*":
            n = int(rest)
            if n == -1:
                return None
            return [self.read() for _ in range(n)]
        raise RuntimeError("bad RESP reply %r" % line)

    def close(self):
        for obj in (self.f, self.sock):
            try:
                obj.close()
            except OSError:
                pass


class Node:
    def __init__(self, server, workdir, port, name, active_replica=True, threads=2):
        self.server = server
        self.dir = os.path.join(workdir, name)
        os.makedirs(self.dir, exist_ok=True)
        self.port = port
        self.name = name
        self.conf = os.path.join(workdir, name + ".conf")
        self.log = os.path.join(workdir, name + ".log")
        lines = [
            "port %d" % port,
            "bind 127.0.0.1",
            "dir %s" % self.dir,
            "daemonize no",
            "server-threads %d" % threads,
            'save ""',
            "appendonly no",
            "repl-diskless-sync yes",
            "repl-diskless-sync-delay 0",
            "maxmemory 512mb",
            "maxmemory-policy volatile-lru",
            "logfile %s" % self.log,
        ]
        if active_replica:
            lines.append("active-replica yes")
            lines.append("multi-master yes")
        with open(self.conf, "w") as f:
            f.write("\n".join(lines) + "\n")
        self.proc = None

    def start(self):
        self.proc = subprocess.Popen(
            [self.server, self.conf],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        for _ in range(200):
            try:
                c = Resp(self.port)
                if c.cmd("ping") == "PONG":
                    c.close()
                    return
                c.close()
            except (OSError, RuntimeError):
                time.sleep(0.05)
        raise RuntimeError("%s did not start:\n%s" % (self.name, self.log_tail()))

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.proc = None

    def cli(self, timeout=10.0):
        return Resp(self.port, timeout=timeout)

    def info(self, section):
        c = self.cli()
        try:
            return c.cmd("info", section).decode()
        finally:
            c.close()

    def log_text(self):
        try:
            return open(self.log, "rb").read().decode(errors="replace")
        except OSError:
            return ""

    def log_tail(self, n=40):
        return "\n".join(self.log_text().splitlines()[-n:])


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


def parse_keyspace(node, db="db0"):
    for line in node.info("keyspace").splitlines():
        if line.startswith(db + ":"):
            fields = dict(kv.split("=") for kv in line.split(":", 1)[1].split(","))
            return int(fields["keys"]), int(fields["expires"])
    return 0, 0


def actual_ttls(node, db=0):
    c = node.cli()
    try:
        if db != 0:
            c.cmd("select", db)
        cursor = "0"
        total = with_ttl = plain = 0
        while True:
            cursor, keys = c.cmd("scan", cursor, "count", "1000")
            cursor = cursor.decode() if isinstance(cursor, bytes) else cursor
            for key in keys:
                total += 1
                pttl = c.cmd("pttl", key)
                if pttl == -1:
                    plain += 1
                elif pttl >= 0:
                    with_ttl += 1
            if cursor == "0":
                return total, with_ttl, plain
    finally:
        c.close()


def wait_masters_up(node, count, timeout=30.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        info = node.info("replication")
        cm = 0
        gl = ""
        for line in info.splitlines():
            if line.startswith("connected_masters:"):
                cm = int(line.split(":", 1)[1])
            elif line.startswith("master_global_link_status:"):
                gl = line.split(":", 1)[1].strip()
        if cm == count and gl == "up":
            return
        time.sleep(0.1)
    raise AssertionError(
        "%s: expected %d masters up, got:\n%s\nlog:\n%s"
        % (node.name, count, node.info("replication"), node.log_tail())
    )


def wait_key(node, key, want_val, db=0, timeout=15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        c = node.cli()
        try:
            if db != 0:
                c.cmd("select", db)
            val = c.cmd("get", key)
            if val == want_val:
                return
        finally:
            c.close()
        time.sleep(0.05)
    raise AssertionError("%s: key %r did not converge to %r" % (node.name, key, want_val))


def bgsave_ok(node):
    c = node.cli()
    try:
        c.cmd("bgsave")
    finally:
        c.close()
    for _ in range(150):
        time.sleep(0.1)
        info = node.info("persistence")
        if "rdb_bgsave_in_progress:0" in info:
            return "rdb_last_bgsave_status:ok" in info
    return False


def client_counts(node):
    info = node.info("clients")
    blocked = in_to = None
    for line in info.splitlines():
        if line.startswith("blocked_clients:"):
            blocked = int(line.split(":", 1)[1])
        elif line.startswith("clients_in_timeout_table:"):
            in_to = int(line.split(":", 1)[1])
    return blocked, in_to


def wait_counts_zero(node, timeout=5.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = client_counts(node)
        if last == (0, 0):
            return
        time.sleep(0.05)
    raise AssertionError("%s: expected (0, 0) blocked/timeout_table, got %r" % (node.name, last))


def assert_clean_logs(nodes):
    for node in nodes:
        log = node.log_text()
        expect("ASSERTION FAILED" not in log, "%s: ASSERTION FAILED in log:\n%s" % (node.name, node.log_tail()))
        expect(
            "scanning clients_timeout_table" not in log,
            "%s: timeout-table fallback scan triggered:\n%s" % (node.name, node.log_tail()),
        )


def check_keyspace_consistent(node, db="db0", db_num=0):
    keys, expires = parse_keyspace(node, db)
    total, with_ttl, plain = actual_ttls(node, db_num)
    expect(
        keys == total and expires == with_ttl,
        "%s %s: INFO(keys=%d,expires=%d) != actual(total=%d,ttl=%d,plain=%d)"
        % (node.name, db, keys, expires, total, with_ttl, plain),
    )
    return keys, expires


def run_mixed_ring_and_rdb_compat(old_server, new_server, mid_server, workdir, base_port):
    # --- Part 1: 3-node active-replica multi-master ring (A=old, B=new, C=new) ---
    a = Node(old_server, workdir, base_port + 0, "ring_old_a")
    b = Node(new_server, workdir, base_port + 1, "ring_new_b")
    c = Node(mid_server or new_server, workdir, base_port + 2, "ring_mid_c" if mid_server else "ring_new_c")
    nodes = [a, b, c]
    for n in nodes:
        n.start()

    try:
        # Seed diverse data on old node A (older binary)
        cli = a.cli()
        now_ms = int(time.time() * 1000)
        for i in range(40):
            cli.cmd("set", "seed:ttl:%d" % i, "v:%d" % i, "pxat", now_ms + 3600_000)
        for i in range(40):
            cli.cmd("set", "seed:plain:%d" % i, "p:%d" % i)
        cli.cmd("hset", "seed:hash", "f1", "v1", "f2", "v2")
        cli.cmd("rpush", "seed:list", "l1", "l2", "l3")
        cli.cmd("zadd", "seed:zset", "1.5", "m1", "2.5", "m2")
        cli.cmd("select", 2)
        cli.cmd("xadd", "events:stream", "*", "src", "old_a", "seq", "1")
        cli.cmd("xgroup", "create", "events:stream", "grp1", "0")
        cli.cmd("xadd", "events:stream", "*", "src", "old_a", "seq", "2")
        cli.close()

        # Connect full 3-node mesh: B & C sync from A (old -> new), then A syncs from B & C
        for node, peers in ((b, [a, c]), (c, [a, b]), (a, [b, c])):
            cl = node.cli()
            for peer in peers:
                cl.cmd("replicaof", "127.0.0.1", peer.port)
            cl.close()

        for n in nodes:
            wait_masters_up(n, 2)

        # Verify old -> new full sync convergence
        for n in nodes:
            wait_key(n, "seed:plain:39", b"p:39")
            wait_key(n, "seed:ttl:39", b"v:39")
            check_keyspace_consistent(n, "db0", 0)

        # Live multi-master writes from all 3 nodes (old & new)
        for writer, tag in ((a, "from_old_a"), (b, "from_new_b"), (c, "from_new_c")):
            cl = writer.cli()
            cl.cmd("set", "live:" + tag, tag)
            cl.cmd("set", "live:ttl:" + tag, tag, "ex", "3600")
            cl.close()

        for n in nodes:
            for tag in ("from_old_a", "from_new_b", "from_new_c"):
                wait_key(n, "live:" + tag, tag.encode())
                wait_key(n, "live:ttl:" + tag, tag.encode())
            keys, expires = check_keyspace_consistent(n, "db0", 0)
            expect(keys == 89 and expires == 43, "%s expected 89/43, got %d/%d" % (n.name, keys, expires))
            expect(bgsave_ok(n), "%s: BGSAVE failed on mixed ring" % n.name)

        print("PASS: 3-node mixed ring old->new sync and multi-master writes converged")

        # --- Full sync new -> old (restart old node A empty, sync from B & C) ---
        a.stop()
        rdb_a_orig = os.path.join(a.dir, "dump.rdb")
        rdb_old_saved = os.path.join(workdir, "from_old.rdb")
        expect(os.path.isfile(rdb_a_orig), "old node dump.rdb missing")
        shutil.copy2(rdb_a_orig, rdb_old_saved)
        os.remove(rdb_a_orig)

        # Write extra data on new node B while old node A is offline
        cl = b.cli()
        cl.cmd("set", "offline:plain", "from_new_while_old_down")
        cl.cmd("set", "offline:ttl", "ttl_val", "ex", "3600")
        cl.close()
        wait_key(c, "offline:plain", b"from_new_while_old_down")

        a.start()
        cl = a.cli()
        cl.cmd("replicaof", "127.0.0.1", b.port)
        cl.cmd("replicaof", "127.0.0.1", c.port)
        cl.close()
        wait_masters_up(a, 2)
        wait_key(a, "offline:plain", b"from_new_while_old_down")
        wait_key(a, "offline:ttl", b"ttl_val")
        keys_a, exp_a = check_keyspace_consistent(a, "db0", 0)
        expect(keys_a == 91 and exp_a == 44, "old A after new->old full sync: got %d/%d" % (keys_a, exp_a))

        # Verify stream & consumer group survived new -> old full sync
        cl = a.cli()
        cl.cmd("select", 2)
        groups = cl.cmd("xinfo", "groups", "events:stream")
        expect(isinstance(groups, list) and len(groups) >= 1, "old A missing stream consumer group")
        cl.close()
        expect(bgsave_ok(a), "old A: BGSAVE failed after new->old full sync")
        expect(bgsave_ok(b), "new B: BGSAVE failed")

        rdb_new_saved = os.path.join(workdir, "from_new.rdb")
        shutil.copy2(os.path.join(b.dir, "dump.rdb"), rdb_new_saved)
        print("PASS: full sync new->old and BGSAVE verified")

        # --- Part 3: Streams + XREADGROUP BLOCK under load with client disconnects ---
        for n in nodes:
            cl = n.cli()
            cl.cmd("select", 3)
            try:
                cl.cmd("xgroup", "create", "load:stream", "workers", "$", "mkstream")
            except RuntimeError as e:
                if "BUSYGROUP" not in str(e):
                    raise
            cl.close()
        time.sleep(0.3)

        errors = []

        def worker_loop(target_node, producer_node, wid):
            try:
                prod = producer_node.cli()
                prod.cmd("select", 3)
                for i in range(40):
                    r = target_node.cli()
                    r.cmd("select", 3)
                    r.send_cmd(
                        "xreadgroup", "group", "workers", "c-%d-%d" % (wid, i),
                        "block", "400", "streams", "load:stream", ">",
                    )
                    time.sleep(0.01)
                    if i % 2 == 0:
                        # Wake up via XADD on another node in the ring, read, ACK, then close
                        prod.cmd("xadd", "load:stream", "*", "w", str(wid), "i", str(i))
                        try:
                            reply = r.read()
                            if reply and reply[0][1]:
                                msg_id = reply[0][1][0][0]
                                r.cmd("xack", "load:stream", "workers", msg_id)
                        except (OSError, RuntimeError):
                            pass
                        r.close()
                    else:
                        # Abruptly disconnect while blocked in clients_timeout_table
                        r.close()
                prod.close()
            except Exception as exc:
                errors.append("%s worker %d: %r" % (target_node.name, wid, exc))

        threads = [
            threading.Thread(target=worker_loop, args=(a, b, 1)),
            threading.Thread(target=worker_loop, args=(b, c, 2)),
            threading.Thread(target=worker_loop, args=(c, a, 3)),
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        expect(not errors, "stream load errors: %r" % (errors,))

        # Churn buffers and wait past the 400ms timeout window on all 3 nodes
        payload = ("\r\n$1\r\n" * 1024).encode()
        for n in nodes:
            cl = n.cli()
            for j in range(10):
                cl.cmd("set", "churn:%s:%d" % (n.name, j), payload)
            cl.close()
        time.sleep(0.8)

        for n in nodes:
            wait_counts_zero(n)
            cl = n.cli()
            expect(cl.cmd("ping") == "PONG", "%s unresponsive after stream disconnect load" % n.name)
            cl.close()
        assert_clean_logs(nodes)
        print("PASS: streams + XREADGROUP BLOCK under load with client disconnects on mixed 3-node ring")
    finally:
        for n in nodes:
            n.stop()

    # --- Part 2: Bidirectional dump.rdb cross-load (upgrade & rollback) ---
    # 2a: old dump.rdb -> new server (upgrade)
    upg = Node(new_server, workdir, base_port + 3, "rdb_old_to_new", active_replica=False)
    shutil.copy2(rdb_old_saved, os.path.join(upg.dir, "dump.rdb"))
    upg.start()
    try:
        keys, expires = check_keyspace_consistent(upg, "db0", 0)
        expect(keys == 89 and expires == 43, "old->new RDB load: expected 89/43, got %d/%d" % (keys, expires))
        cl = upg.cli()
        expect(cl.cmd("hget", "seed:hash", "f1") == b"v1", "old->new RDB hash mismatch")
        expect(cl.cmd("lrange", "seed:list", "0", "-1") == [b"l1", b"l2", b"l3"], "old->new RDB list mismatch")
        cl.cmd("select", 2)
        expect(len(cl.cmd("xinfo", "groups", "events:stream")) >= 1, "old->new RDB stream group missing")
        cl.close()
        expect(bgsave_ok(upg), "old->new RDB: BGSAVE failed")
        assert_clean_logs([upg])
    finally:
        upg.stop()

    # 2b: new dump.rdb -> old server (rollback)
    rb = Node(old_server, workdir, base_port + 4, "rdb_new_to_old", active_replica=False)
    shutil.copy2(rdb_new_saved, os.path.join(rb.dir, "dump.rdb"))
    rb.start()
    try:
        keys, expires = check_keyspace_consistent(rb, "db0", 0)
        expect(keys == 91 and expires == 44, "new->old RDB load: expected 91/44, got %d/%d" % (keys, expires))
        cl = rb.cli()
        expect(cl.cmd("get", "offline:plain") == b"from_new_while_old_down", "new->old RDB key mismatch")
        expect(cl.cmd("pttl", "offline:ttl") > 0, "new->old RDB TTL lost")
        expect(cl.cmd("pttl", "offline:plain") == -1, "new->old RDB plain key got bogus TTL")
        cl.cmd("select", 2)
        expect(len(cl.cmd("xinfo", "groups", "events:stream")) >= 1, "new->old RDB stream group missing")
        cl.close()
        expect(bgsave_ok(rb), "new->old RDB: BGSAVE failed")
        assert_clean_logs([rb])
    finally:
        rb.stop()

    print("PASS: bidirectional dump.rdb cross-load (old->new upgrade and new->old rollback)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old-server", required=True, help="path to older keydb-server (e.g. 6.3.4)")
    ap.add_argument("--new-server", required=True, help="path to newer keydb-server (e.g. 6.3.6)")
    ap.add_argument("--mid-server", help="a third version for node C")
    ap.add_argument("--base-port", type=int, default=27501)
    ap.add_argument("--keep", action="store_true")
    args = ap.parse_args()

    workdir = tempfile.mkdtemp(prefix="keydb-compat-3node-")
    try:
        run_mixed_ring_and_rdb_compat(args.old_server, args.new_server, args.mid_server, workdir, args.base_port)
    finally:
        if args.keep:
            print("kept %s" % workdir)
        else:
            shutil.rmtree(workdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
