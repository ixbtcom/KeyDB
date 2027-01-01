#!/usr/bin/env python3
"""PSYNC after a restart of an active-replica node: backlog, replid and offset.

After loading its RDB a node has the replication ID and offset it had before,
but up to 6.3.5 it had no replication backlog until its own PSYNC to another
master succeeded.  A replica that asked for exactly the next byte before that
moment got "lack of backlog", a new replid and a full resync, and so did every
other replica.  Writes made in the same window were not counted in the offset.

Part 1 speaks the replication protocol over a raw socket, so nothing depends
on timing: the node's only master is an unreachable port, it can never do its
own partial resync first.

  next-byte     clean restart, the replica asks for offset+1: partial resync
  early-write   a write made before the replica returns is delivered to it
  reconnect     the ID given in +CONTINUE works for the next reconnect
  stale-rdb     kill -9 after unsaved writes: the replica is ahead of the RDB,
                partial must be refused
  stale-passed  the same, but the node has meanwhile written past the offset
                of the replica: partial would silently skip data, refuse
  behind        the replica is behind the RDB, history is gone: refuse
  foreign-id    unknown replication ID: refuse
  old-peer      an active replica up to 6.3.5 ignores the new ID in +CONTINUE: it
                gets it with an empty full copy, the stream goes on without a gap
  old-peer-first  the same when it returns before the node has met it as a master
  old-peer-late  the same after an RDB that loads longer than the node waits
  old-peer-slow  its answer to CONFIG GET comes after the timeout: it must not be
                taken for the answer to PSYNC, that ends in a full copy
  old-peer-flushes  a replica that would flush its data (swapdb, not active), one
                we cannot ask and one that remembers the ID: +CONTINUE as before
  ahead-of-old  one replica has continued with the old ID, another had read more
                of the history lost by a kill -9: the old ID must stay refused
                past the RDB, for every replica and at any time
  full-copy     the node has loaded a full copy from its own master before the
                replica returns: the old ID must still work, and the loaded
                keys must come in the stream
  full-copy-alone  the same with no replica attached during the load: the loaded
                keys are not in the backlog, a partial must not hide them

Part 2 (--ring) restarts every node of a three-node multi-master ring in turn
under write load and drops the replication links after each restart: sync_full
must not grow and all stream IDs must match on all nodes.  One node is behind
a slow link, otherwise the restarted node always wins the race on localhost.

Usage: repro_restart_backlog_psync.py --server path/to/keydb-server
           [--only CASE] [--ring] [--rounds N]
Exit code 0 = pass, 1 = regression.
"""

import argparse
import os
import queue
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


class Conn:
    def __init__(self, port, timeout=10.0):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self.f = self.sock.makefile("rb")

    def send(self, *args):
        out = [b"*%d\r\n" % len(args)]
        for a in args:
            a = a if isinstance(a, bytes) else str(a).encode()
            out.append(b"$%d\r\n%s\r\n" % (len(a), a))
        self.sock.sendall(b"".join(out))

    def read(self):
        line = self.f.readline()
        while line == b"\n":  # keepalive of a master preparing an RDB
            line = self.f.readline()
        if not line:
            raise ConnectionError("connection closed")
        kind, rest = line[:1], line[1:].rstrip(b"\r\n")
        if kind == b"+":
            return rest.decode()
        if kind == b"-":
            raise RuntimeError(rest.decode())
        if kind == b":":
            return int(rest)
        if kind == b"$":
            return None if rest == b"-1" else self.f.read(int(rest) + 2)[:-2]
        if kind == b"*":
            return None if rest == b"-1" else [self.read() for _ in range(int(rest))]
        raise RuntimeError("bad reply %r" % line)

    def cmd(self, *args):
        self.send(*args)
        return self.read()

    def drain(self):
        """What the buffered reader has already taken from the socket."""
        self.sock.settimeout(0)
        return self.f.read(len(self.f.peek()))

    def close(self):
        self.f.close()
        self.sock.close()


class Node:
    def __init__(self, server, workdir, name, masters=()):
        self.server, self.name = server, name
        self.port = free_port()
        self.dir = os.path.join(workdir, name)
        os.makedirs(self.dir)
        self.log = os.path.join(workdir, name + ".log")
        self.rdb = os.path.join(self.dir, "dump.rdb")
        self.conf = os.path.join(workdir, name + ".conf")
        self.proc = None
        self.write_conf(masters)

    def write_conf(self, masters, extra=()):
        lines = [
            "port %d" % self.port, "bind 127.0.0.1", "dir %s" % self.dir,
            "logfile %s" % self.log, "daemonize no", "server-threads 2",
            "active-replica yes", "multi-master yes", "save 3600 1",
            "appendonly no", "repl-diskless-sync yes", "repl-diskless-sync-delay 0",
            "repl-backlog-size 16mb", "repl-ping-replica-period 3600",
        ] + ["replicaof 127.0.0.1 %d" % p for p in masters] + list(extra)
        with open(self.conf, "w") as f:
            f.write("\n".join(lines) + "\n")

    def start(self):
        self.proc = subprocess.Popen([self.server, self.conf],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(600):
            try:
                if self.info()["loading"] == "0":
                    return
            except (OSError, RuntimeError, KeyError):
                pass
            time.sleep(0.02)
        raise RuntimeError("%s did not start:\n%s" % (self.name, self.tail()))

    def stop(self, sig=signal.SIGTERM):
        if self.proc and self.proc.poll() is None:
            self.proc.send_signal(sig)
            self.proc.wait(timeout=60)
        self.proc = None

    def call(self, *args, db=None):
        c = Conn(self.port)
        try:
            if db is not None:
                c.cmd("select", db)
            return c.cmd(*args)
        finally:
            c.close()

    def info(self):
        out = {}
        for line in self.call("info", "all").decode().splitlines():
            if ":" in line and line[0] != "#":
                k, v = line.split(":", 1)
                out.setdefault(k, v)
        return out

    def links(self):
        text = self.call("info", "replication").decode()
        up = sum(1 for line in text.splitlines()
                 if line.startswith("master") and line.endswith("link_status:up")
                 and "global" not in line)
        return up, text.count("state=online")

    def tail(self, n=30):
        try:
            with open(self.log, errors="replace") as f:
                return "".join(f.readlines()[-n:])
        except OSError:
            return ""


def rdb_history(path):
    """(repl-id, repl-offset) from the AUX fields of an RDB file."""
    with open(path, "rb") as f:
        data = f.read(4096)
    pos, aux = 9, {}

    def string(pos):
        b = data[pos]
        if b >> 6 == 0:
            n = b & 63
            return data[pos + 1:pos + 1 + n], pos + 1 + n
        if b >> 6 == 1:
            n = (b & 63) << 8 | data[pos + 1]
            return data[pos + 2:pos + 2 + n], pos + 2 + n
        size = {0xC0: 1, 0xC1: 2, 0xC2: 4}[b]
        return int.from_bytes(data[pos + 1:pos + 1 + size], "little", signed=True), pos + 1 + size

    while data[pos] == 0xFA:
        key, pos = string(pos + 1)
        aux[key], pos = string(pos)
    return aux[b"repl-id"].decode(), int(aux[b"repl-offset"])


class Replica:
    """A replica of our own: handshake, PSYNC and the raw replication stream."""

    def __init__(self, node, replid="?", offset=-1, port=1, uuid=None, new_version=False):
        self.c = Conn(node.port)
        self.c.cmd("replconf", "listening-port", port)
        self.c.cmd("replconf", "capa", "eof", "capa", "psync2")
        if new_version:
            self.c.cmd("replconf", "capa", "remembers-new-id")
        if uuid:
            self.c.cmd("replconf", "uuid", uuid)
        try:
            self.reply, self.retry = self.c.cmd("psync", replid, offset), False
        except RuntimeError as e:
            expect(str(e).startswith("LOADING"), "PSYNC got %s" % e)
            self.reply, self.retry, self.partial = str(e), True, False
            self.c.close()
            return
        self.partial = self.reply.startswith("CONTINUE")
        if self.partial:
            self.replid = (self.reply.split() + [replid])[1]
            self.offset = offset - 1
        else:
            _, self.replid, off = self.reply.split()
            self.offset = int(off)
            self.rdb = self.read_rdb()
        self.pending = self.c.drain()  # from here on the stream is read from the socket

    def read_rdb(self):
        line = self.c.f.readline()
        while line == b"\n":
            line = self.c.f.readline()
        expect(line[:1] == b"$", "RDB header expected, got %r" % line)
        if line.startswith(b"$EOF:"):
            mark, buf = line[5:-2], b""
            while not buf.endswith(mark):
                buf += self.c.f.read(1)
            return buf[:-len(mark)]
        return self.c.f.read(int(line[1:]))

    def read_until(self, needle, timeout=5.0):
        self.c.sock.settimeout(0.2)
        buf, end = self.pending, time.time() + timeout
        self.pending = b""
        while needle not in buf and time.time() < end:
            try:
                part = self.c.sock.recv(65536)
            except socket.timeout:
                # the first ACK after a diskless sync may come too early
                self.c.send("replconf", "ack", self.offset + len(buf))
                continue
            if not part:
                break
            buf += part
        self.offset += len(buf)
        return needle in buf

    def read_exactly(self, size, timeout=10.0):
        self.c.sock.settimeout(timeout)
        buf, self.pending = self.pending, b""
        while len(buf) < size:
            part = self.c.sock.recv(1 << 18)
            expect(part, "the stream ended after %d of %d bytes" % (len(buf), size))
            buf += part
        self.offset += len(buf)
        return buf

    def expect_stream_from(self, offset, timeout=5.0):
        """The reply gave this offset, and the next byte starts a command."""
        expect(self.offset == offset, "the reply has the offset %d instead of %d" % (self.offset, offset))
        self.c.sock.settimeout(timeout)
        while self.pending.count(b"\r\n") < 3:
            part = self.c.sock.recv(65536)
            expect(part, "no stream")
            self.pending += part
        expect(re.match(rb"\*\d+\r\n\$7\r\nRREPLAY\r\n", self.pending),
               "the stream starts inside a command: %r" % self.pending[:60])

    def close(self):
        self.c.close()


def seeded_node(server, workdir, name, master=None):
    node = Node(server, workdir, name, masters=[master or free_port()])
    node.start()
    r = Replica(node)
    expect(not r.partial, "the first sync must be full")
    for i in range(20):
        node.call("set", "seed:%d" % i, "x" * 50)
    node.call("set", "seed:last", "SEEDLAST")
    expect(r.read_until(b"SEEDLAST"), "%s: no replication stream" % name)
    return node, r


def restarted(server, workdir, name):
    """Clean restart; returns the node and the ID/offset of a fully synced replica."""
    node, r = seeded_node(server, workdir, name)
    node.stop()
    r.read_until(b"\0nothing", timeout=0.3)
    r.close()
    replid, offset = rdb_history(node.rdb)
    expect((replid, offset) == (r.replid, r.offset),
           "the replica is at %s:%d, the RDB at %s:%d" % (r.replid, r.offset, replid, offset))
    node.start()
    return node, replid, offset


def stale(server, workdir, name, master=None):
    """kill -9 after BGSAVE and more writes; the replica is ahead of the RDB."""
    node, r = seeded_node(server, workdir, name, master)
    node.call("save")
    saved = rdb_history(node.rdb)
    for i in range(20):
        node.call("set", "lost:%d" % i, "y" * 50)
    node.call("set", "lost:last", "LOSTLAST")
    expect(r.read_until(b"LOSTLAST"), "%s: no replication stream" % name)
    node.stop(signal.SIGKILL)
    r.close()
    expect(saved[0] == r.replid and saved[1] < r.offset, "the RDB must be behind the replica")
    node.start()
    return node, r.replid, r.offset, saved[1]


def case_next_byte(server, workdir):
    node, replid, offset = restarted(server, workdir, "next")
    try:
        r = Replica(node, replid, offset + 1)
        expect(r.partial, "PSYNC %s %d got %r\n%s" % (replid, offset + 1, r.reply, node.tail(8)))
        node.call("set", "after", "AFTERRESTART")
        expect(r.read_until(b"AFTERRESTART"), "the stream does not continue")
        expect(node.info()["sync_full"] == "0", "sync_full grew")
        r.close()
    finally:
        node.stop()


def case_early_write(server, workdir):
    node, replid, offset = restarted(server, workdir, "early")
    try:
        node.call("set", "early", "EARLYWRITE")
        r = Replica(node, replid, offset + 1)
        expect(r.partial, "PSYNC got %r" % r.reply)
        expect(r.read_until(b"EARLYWRITE"), "a write before the PSYNC is lost for the replica")
        r.close()
    finally:
        node.stop()


def case_reconnect(server, workdir):
    node, replid, offset = restarted(server, workdir, "reconnect")
    try:
        r = Replica(node, replid, offset + 1)
        expect(r.partial, "PSYNC got %r" % r.reply)
        node.call("set", "k1", "FIRSTPART")
        expect(r.read_until(b"FIRSTPART"), "no stream")
        r.close()
        node.call("set", "k2", "SECONDPART")
        r2 = Replica(node, r.replid, r.offset + 1)
        expect(r2.partial, "reconnect with %s got %r" % (r.replid, r2.reply))
        expect(r2.read_until(b"SECONDPART"), "no stream after the reconnect")
        r2.close()
    finally:
        node.stop()


def case_stale_rdb(server, workdir):
    node, replid, ahead, _ = stale(server, workdir, "stale")
    try:
        r = Replica(node, replid, ahead + 1)
        expect(not r.partial, "partial resync accepted for a replica ahead of the RDB")
        r.close()
    finally:
        node.stop()


def case_stale_passed(server, workdir):
    node, replid, ahead, saved = stale(server, workdir, "passed")
    try:
        # A partial of the node itself is what created the backlog up to 6.3.5.
        # Here a replica at the saved offset does it, where the server allows it.
        Replica(node, replid, saved + 1, port=2).close()
        i = 0
        while int(node.info()["master_repl_offset"]) <= ahead + 200:
            node.call("set", "new:%d" % i, "z" * 50)
            i += 1
            expect(i < 5000, "the offset does not move")
        r = Replica(node, replid, ahead + 1)
        expect(not r.partial, "partial resync skipped %d bytes the replica never had"
               % (ahead - saved))
        r.close()
    finally:
        node.stop()


def case_behind(server, workdir):
    node, replid, offset = restarted(server, workdir, "behind")
    try:
        r = Replica(node, replid, offset - 10)
        expect(not r.partial, "partial resync accepted without the history")
        r.close()
    finally:
        node.stop()


def case_foreign_id(server, workdir):
    node, _, offset = restarted(server, workdir, "foreign")
    try:
        r = Replica(node, "f" * 40, offset + 1)
        expect(not r.partial, "partial resync accepted for an unknown ID")
        r.close()
    finally:
        node.stop()


class OldPeer:
    """The master side of an active replica up to 6.3.5: it answers the handshake, no PSYNC."""

    def __init__(self, load_mode, active=True, silent=0.0, slow=0.0):
        self.uuid, self.commands = str(uuid.uuid4()), []
        self.slow = slow  # delay of the next reply to CONFIG GET
        self.capa = "+OK active-replica" if active else "+OK"
        self.load_mode, self.silent_until, self.asked = load_mode, time.time() + silent, False
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while True:
            try:
                sock = self.srv.accept()[0]
            except OSError:
                return
            if time.time() < self.silent_until:
                sock.close()
            else:
                threading.Thread(target=self.serve, args=(sock,), daemon=True).start()

    def serve(self, sock):
        f = sock.makefile("rb")
        try:
            while True:
                args = [f.read(int(f.readline()[1:]) + 2)[:-2].decode() for _ in range(int(f.readline()[1:]))]
                self.commands.append(args[0])
                if args[0] == "CONFIG":
                    delay, self.slow = self.slow, 0
                    time.sleep(delay)
                    self.asked = True
                    reply = "-NOPERM this user has no permissions" if self.load_mode is None else \
                        "*2\r\n$18\r\nrepl-diskless-load\r\n$%d\r\n%s" % (len(self.load_mode), self.load_mode)
                elif args[0] == "PSYNC":
                    reply = "-LOADING not now"
                else:
                    reply = {"capa": self.capa, "uuid": "+" + self.uuid}.get(args[1] if args[1:] else "", "+OK")
                sock.sendall(reply.encode() + b"\r\n")
        except (OSError, ValueError):
            sock.close()

    def close(self):
        self.srv.close()


EMPTY_RDB = b"REDIS0009\xff" + bytes(8)


def old_peer(server, workdir, name, *args, new_version=False, load_delay=0, **kw):
    """How a restarted node answers a replica that is also its master; its PSYNC reply."""
    peer = OldPeer(*args, **kw)
    node = Node(server, workdir, name, masters=[peer.port])
    try:
        node.start()
        r = Replica(node)
        node.call("set", "seed:last", "SEEDLAST")
        expect(r.read_until(b"SEEDLAST"), "no replication stream")
        node.stop()
        r.read_until(b"\0nothing", timeout=0.3)
        r.close()
        peer.asked, peer.slow = False, kw.get("slow", 0)
        peer.commands.clear()
        if load_delay:
            node.write_conf([peer.port], ["key-load-delay %d" % (load_delay * 1000000)])
            peer.silent_until = float("inf")
        node.start()
        peer.silent_until = time.time() + kw.get("silent", 0)
        if not kw.get("silent"):
            wait_for("the handshake of the node with its master", lambda: peer.asked, 10)
        node.call("set", "early", "EARLYWRITE")
        for tries in range(8):
            again = Replica(node, r.replid, r.offset + 1, uuid=peer.uuid, new_version=new_version)
            if not again.retry:
                break
            time.sleep(1)
        expect(again.partial or again.rdb == EMPTY_RDB, "a full copy instead of a partial resync")
        expect("SYNC" not in peer.commands, "the node fell back to SYNC: %s" % peer.commands)
        again.expect_stream_from(r.offset)
        expect(again.read_until(b"EARLYWRITE"), "the stream does not continue at the old offset")
        expect(node.info()["sync_full"] == "0", "sync_full grew")
        again.close()
        if not again.partial:
            expect(again.replid != r.replid, "no new ID")
            node.call("set", "later", "SECONDPART")
            third = Replica(node, again.replid, again.offset + 1, uuid=peer.uuid)
            expect(third.partial, "the new ID got %r" % third.reply)
            expect(third.read_until(b"SECONDPART"), "no stream after the reconnect")
            third.close()
        return again, tries
    finally:
        node.stop()
        peer.close()


def case_old_peer(server, workdir):
    r, _ = old_peer(server, workdir, "oldpeer", "disabled")
    expect(not r.partial, "an old active replica must get the new ID with an empty full copy: %r" % r.reply)


def case_old_peer_first(server, workdir):
    r, tries = old_peer(server, workdir, "oldpeerfirst", "disabled", silent=2.5)
    expect(tries, "the node could not know this replica yet, it must ask for a retry")
    expect(not r.partial, "after the retry: %r" % r.reply)


def case_old_peer_late(server, workdir):
    r, tries = old_peer(server, workdir, "oldpeerlate", "disabled", silent=2.5, load_delay=11)
    expect(tries, "the node could not know this replica yet, it must ask for a retry")
    expect(not r.partial, "after the retry: %r" % r.reply)


def case_old_peer_slow(server, workdir):
    r, _ = old_peer(server, workdir, "oldpeerslow", "disabled", slow=6)
    expect(not r.partial, "after the slow reply: %r" % r.reply)


def case_old_peer_flushes(server, workdir):
    for name, args, kw in (("swapdb", ("swapdb",), {}), ("noperm", (None,), {}),
                           ("passive", ("disabled",), {"active": False}),
                           ("newversion", ("disabled",), {"new_version": True})):
        r, _ = old_peer(server, workdir, "peer-" + name, *args, **kw)
        expect(r.partial, "%s: an empty full copy would destroy or not help: %r" % (name, r.reply))


def case_ahead_of_old(server, workdir):
    """The node came back with a stale RDB and one replica has continued from there.

    Another replica had read more of the lost history. The first one takes a
    full copy from it and with the copy its position: the old ID at an offset
    that exists in the new history too, but means something else there.
    """
    peer = OldPeer("disabled")
    node, replid, ahead, saved = stale(server, workdir, "aheadold", peer.port)
    try:
        wait_for("the handshake after the restart", lambda: peer.commands.count("CONFIG") > 0)
        r = Replica(node, replid, saved + 1, port=7, uuid=peer.uuid)
        expect(not r.partial and r.rdb == EMPTY_RDB, "the replica did not reach the new branch: %r" % r.reply)
        node.call("set", "part", "NEWHISTORY")
        expect(r.read_until(b"NEWHISTORY"), "no stream")
        r.close()
        expect(r.offset < ahead, "the replica has read too much for this case")
        for i in range(60):
            node.call("set", "new:%d" % i, "z" * 50)
        again = Replica(node, replid, ahead + 1, port=7, uuid=peer.uuid)
        expect(not again.partial and again.rdb != EMPTY_RDB, "PSYNC %d accepted, the replica never gets %d..%d" % (ahead + 1, r.offset + 1, ahead))
        again.close()
    finally:
        node.stop()
        peer.close()


def after_full_copy(server, workdir, name, with_replica):
    """The restarted node takes a full copy, then a replica returns with the old ID."""
    port = free_port()
    node = Node(server, workdir, name, masters=[port])
    master = Node(server, workdir, name + "-master")
    master.port = port
    master.write_conf([])
    other = None
    try:
        node.start()
        r = Replica(node)
        node.call("set", "seed", "SEEDLAST")
        expect(r.read_until(b"SEEDLAST"), "no replication stream")
        node.stop()
        r.read_until(b"\0nothing", timeout=0.3)
        r.close()
        replid, offset = rdb_history(node.rdb)
        node.start()
        if with_replica:
            other = Replica(node, replid, offset + 1)
            expect(other.partial, "PSYNC got %r" % other.reply)
        master.start()
        master.call("set", "from-master", "LOADEDKEY")
        wait_for("the full copy", lambda: node.call("get", "from-master") == b"LOADEDKEY"
                 and node.links()[0] == 1)
        if not with_replica:
            expect("Loading DB in memory" in node.tail(200), "the key did not come in a full copy")
        r = Replica(node, replid, offset + 1)
        if with_replica:
            expect(r.partial, "PSYNC with the old ID got %r\n%s" % (r.reply, node.tail(4)))
        if r.partial:
            expect(r.read_until(b"LOADEDKEY", 3), "partial resync hides a key loaded from the master")
        r.close()
    finally:
        if other:
            other.close()
        node.stop(signal.SIGKILL)
        master.stop(signal.SIGKILL)


def case_full_copy(server, workdir):
    after_full_copy(server, workdir, "fullcopy", True)


def case_full_copy_alone(server, workdir):
    after_full_copy(server, workdir, "alone", False)


CASES = {
    "next-byte": case_next_byte,
    "early-write": case_early_write,
    "reconnect": case_reconnect,
    "stale-rdb": case_stale_rdb,
    "stale-passed": case_stale_passed,
    "behind": case_behind,
    "foreign-id": case_foreign_id,
    "old-peer": case_old_peer,
    "old-peer-first": case_old_peer_first,
    "old-peer-late": case_old_peer_late,
    "old-peer-slow": case_old_peer_slow,
    "old-peer-flushes": case_old_peer_flushes,
    "ahead-of-old": case_ahead_of_old,
    "full-copy": case_full_copy,
    "full-copy-alone": case_full_copy_alone,
}


def wait_for(what, check, timeout=30.0):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if check():
                return
        except (OSError, RuntimeError):
            pass
        time.sleep(0.1)
    raise AssertionError("timeout: " + what)


class SlowLink:
    """TCP proxy with a one-way delay: the first node is far away, as in production.

    A restarted node connects to its masters one by one. With a distant first
    master its own PSYNC finishes after the near peer has already come back,
    which is exactly the order that made 6.3.5 refuse the partial resync.
    """

    def __init__(self, port, delay=0.04):
        self.target, self.delay = port, delay
        self.down_until, self.open = 0.0, []
        self.srv = socket.create_server(("127.0.0.1", 0))
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.accept, daemon=True).start()

    def cut(self, seconds):
        """Drop the link and refuse new connections for a while."""
        self.down_until = time.time() + seconds
        pairs, self.open = self.open, []
        for sock in pairs:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def accept(self):
        while True:
            try:
                near = self.srv.accept()[0]
            except OSError:
                return
            if time.time() < self.down_until:
                near.close()
                continue
            try:
                far = socket.create_connection(("127.0.0.1", self.target), timeout=5)
            except OSError:
                near.close()
                continue
            far.settimeout(None)
            self.open += [near, far]
            for a, b in ((near, far), (far, near)):
                q = queue.Queue()
                threading.Thread(target=self.read, args=(a, q), daemon=True).start()
                threading.Thread(target=self.write, args=(b, q), daemon=True).start()

    def read(self, sock, q):
        data = b"x"
        while data:
            try:
                data = sock.recv(1 << 18)
            except OSError:
                data = b""
            q.put((time.time() + self.delay, data))

    @staticmethod
    def write(sock, q):
        while True:
            at, data = q.get()
            time.sleep(max(0, at - time.time()))
            try:
                if not data:
                    sock.shutdown(socket.SHUT_RDWR)
                    sock.close()
                    return
                sock.sendall(data)
            except OSError:
                return


def stream_ids(node, key):
    return [e[0] for e in node.call("xrange", key, "-", "+")]


class Writers:
    """One writer per node; acked[name] are the stream IDs the node confirmed.

    With shared=True every node also adds elements "name:number" to the same
    stream, list, hash and zset; shared[key] are the confirmed elements.
    """

    def __init__(self, nodes, shared=False, pause=0.001):
        self.pause = pause
        self.stopped = threading.Event()
        self.acked = {n.name: [] for n in nodes}
        self.counted = {n.name: 0 for n in nodes}
        self.shared = {k: set() for k in SHARED} if shared else None
        self.threads = [threading.Thread(target=self.run, args=(n,), daemon=True) for n in nodes]

    def start(self):
        for t in self.threads:
            t.start()

    def stop(self):
        self.stopped.set()
        for t in self.threads:
            if t.ident:
                t.join()

    def run(self, node):
        # Every node has a stream of its own: concurrent XADD to one stream from
        # several masters conflicts by design and would hide a lost entry.
        conn, i = None, 0
        while not self.stopped.is_set():
            try:
                conn = conn or Conn(node.port, timeout=5)
                self.acked[node.name].append(conn.cmd("xadd", "s:" + node.name, "*", "n", i))
                # Never written again: an overwrite would hide a lost SET.
                conn.cmd("set", "k:%s:%d" % (node.name, i), "v%d" % i * 20, "ex", 3600)
                conn.cmd("incr", "count:" + node.name)
                self.counted[node.name] += 1
                i += 1
                if self.shared is not None:
                    item = "%s:%d" % (node.name, i)
                    for key, command in SHARED.items():
                        conn.cmd(*[a.replace("ITEM", item) for a in command])
                        self.shared[key].add(item.encode())
                time.sleep(self.pause)
            except (OSError, RuntimeError):
                conn = None
                time.sleep(0.02)


# The stream is last and never awaited: an entry with an ID below the last one is
# rejected on the other nodes, so concurrent XADD loses entries on a healthy ring.
SHARED = {
    "shared:list": ("rpush", "shared:list", "ITEM"),
    "shared:hash": ("hset", "shared:hash", "ITEM", "1"),
    "shared:zset": ("zadd", "shared:zset", "1", "ITEM"),
    "shared:stream": ("xadd", "shared:stream", "*", "item", "ITEM"),
}


def shared_items(node, key):
    kind = key.split(":")[1]
    if kind == "stream":
        return [e[1][1] for e in node.call("xrange", key, "-", "+")]
    if kind == "list":
        return node.call("lrange", key, 0, -1)
    return node.call("hkeys", key) if kind == "hash" else node.call("zrange", key, 0, -1)


def check_shared(nodes, shared, timeout=20.0):
    """key -> {node: confirmed elements it does not have}; prints a table."""
    out, end = {}, time.time() + timeout
    for key, acked in shared.items():
        while True:
            have = {n.name: shared_items(n, key) for n in nodes}
            lost = {name: acked - set(items) for name, items in have.items()}
            if not any(lost.values()) or time.time() > end or key == "shared:stream":
                break
            time.sleep(0.5)
        out[key] = lost
        print("  %s: %d confirmed, missing %s, duplicates %s" % (
            key, len(acked),
            ", ".join("%s %d" % (n, len(v)) for n, v in lost.items()),
            ", ".join("%s %d" % (n, len(v) - len(set(v))) for n, v in have.items())))
        for name, items in lost.items():
            authors = {}
            for item in items:
                author = item.decode().split(":")[0]
                authors[author] = authors.get(author, 0) + 1
            if authors:
                print("    %s lacks what was written on: %s" % (
                    name, ", ".join("%s %d" % a for a in sorted(authors.items()))))
    return out


def check_streams(nodes, acked, timeout=20.0):
    """Compare the stream IDs of all nodes; returns the list of differences."""
    failures = []
    for n in nodes:
        key = "s:" + n.name
        try:
            wait_for("stream %s" % key,
                     lambda: len({tuple(stream_ids(p, key)) for p in nodes}) == 1, timeout)
        except AssertionError:
            ids = {p.name: stream_ids(p, key) for p in nodes}
            union = sorted(set().union(*ids.values()), key=lambda i: [int(x) for x in i.split(b"-")])
            for name, have in ids.items():
                have = set(have)
                gone = [i for i in union if i not in have]
                print("  %s on %s: %d of %d entries, missing %d: %s .. %s"
                      % (key, name, len(have), len(union), len(gone), gone[:1], gone[-1:]))
            failures.append("stream %s differs" % key)
            continue
        ids = stream_ids(nodes[0], key)
        lost = set(acked[n.name]) - set(ids)
        print("  %s: %d entries on every node, %d acknowledged, %d lost"
              % (key, len(ids), len(acked[n.name]), len(lost)))
        if lost:
            failures.append("%s: acknowledged entries are missing: %d" % (key, len(lost)))
    return failures


def ring(servers, workdir, rounds, expect_full):
    nodes = [Node(s, workdir, "ring%d" % i) for i, s in enumerate(servers)]
    far = SlowLink(nodes[0].port)
    for n in nodes:
        n.write_conf([far.port if p is nodes[0] else p.port for p in nodes if p is not n])
    for n in nodes:
        n.start()
    converged = lambda: all(n.links() == (2, 2) for n in nodes)
    writers = Writers(nodes)
    try:
        wait_for("the ring", converged)
        writers.start()
        time.sleep(1)
        failures = []
        for rnd in range(rounds):
            for n in nodes:
                before = {p.name: int(p.info()["sync_full"]) for p in nodes if p is not n}
                n.stop()
                time.sleep(0.2)
                n.start()
                wait_for("2+2 after the restart of " + n.name, converged)
                time.sleep(0.5)
                # a network blip: the new ID must have reached the peers
                n.call("client", "kill", "type", "replica")
                time.sleep(0.3)
                wait_for("2+2 after the blip on " + n.name, converged)
                full = {p.name: int(p.info()["sync_full"]) - before.get(p.name, 0) for p in nodes}
                print("  round %d restart %s: full resyncs served %s" % (rnd + 1, n.name, full))
                if any(full.values()):
                    failures.append((rnd + 1, n.name, full))
        writers.stop()
        differs = check_streams(nodes, writers.acked)
        sizes = [n.call("dbsize") for n in nodes]
        if len(set(sizes)) != 1:
            differs.append("the number of keys differs: %s" % sizes)
        expect(not differs, "; ".join(differs))
        for n in nodes:
            text = open(n.log, errors="replace").read()
            expect("ASSERTION FAILED" not in text, n.name + ": ASSERTION FAILED")
        expect(expect_full or not failures, "full resyncs after a clean restart: %s" % failures)
    except AssertionError:
        for n in nodes:
            print("--- %s\n%s" % (n.name, n.tail(12)))
        raise
    finally:
        writers.stop()
        for n in nodes:
            n.stop(signal.SIGKILL)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", required=True)
    ap.add_argument("--only", choices=sorted(CASES))
    ap.add_argument("--ring", action="store_true", help="also run the three-node ring")
    ap.add_argument("--ring-only", action="store_true")
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--old-server", help="binary for the first two ring nodes (mixed versions);"
                    " full resyncs are then reported, not failed")
    args = ap.parse_args()
    server = os.path.abspath(args.server)
    failed = 0
    workdir = tempfile.mkdtemp(prefix="keydb-restart-psync-")
    try:
        for name, case in CASES.items():
            if args.ring_only or (args.only and name != args.only):
                continue
            try:
                case(server, workdir)
                print("PASS  " + name)
            except (AssertionError, RuntimeError, OSError) as e:
                failed += 1
                print("FAIL  %s: %s" % (name, e))
        if args.ring or args.ring_only:
            old = os.path.abspath(args.old_server) if args.old_server else server
            try:
                ring([old, old, server], workdir, args.rounds, bool(args.old_server))
                print("PASS  ring")
            except (AssertionError, RuntimeError, OSError) as e:
                failed += 1
                print("FAIL  ring: %s" % e)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    print("RESULT: " + ("FAIL" if failed else "PASS"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
