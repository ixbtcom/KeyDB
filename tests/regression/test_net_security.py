#!/usr/bin/env python3
"""Regression tests for network security fixes in KeyDB 6.3.5.

Covers:
  1. CVE-2023-45145: Unix domain socket chmod() executes before listen() and
     enforces unixsocketperm (0700).
  2. CVE-2025-48367: accept() loop continues past transient per-connection
     errors (e.g. ECONNABORTED) without dropping queued connections or logging
     "Accepting client connection".
  3. CVE-2025-49112: setDeferredReply() safely handles large multi-bulk
     responses under server-threads 2.

Usage: tests/regression/test_net_security.py --server path/to/keydb-server
"""

import argparse
import os
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import time


class Resp:
    def __init__(self, sock):
        self.sock = sock
        self.sock.settimeout(5.0)
        self.f = self.sock.makefile("rb")

    @classmethod
    def tcp(cls, port):
        return cls(socket.create_connection(("127.0.0.1", port), timeout=5.0))

    @classmethod
    def unix(cls, path):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(5.0)
        s.connect(path)
        return cls(s)

    def cmd(self, *args):
        out = [b"*%d\r\n" % len(args)]
        for arg in args:
            if not isinstance(arg, bytes):
                arg = str(arg).encode()
            out.append(b"$%d\r\n" % len(arg))
            out.append(arg)
            out.append(b"\r\n")
        self.sock.sendall(b"".join(out))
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


def wait_ping(conn_fn, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            c = conn_fn()
            try:
                if c.cmd("ping") == "PONG":
                    return
            finally:
                c.close()
        except OSError:
            time.sleep(0.05)
    raise AssertionError("server did not respond to PING within %.1fs" % timeout)


def stop_proc(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def test_cve_2023_45145(server, workdir, port):
    """Verify unixsocketperm is applied (and chmod precedes listen if strace exists)."""
    sock_path = os.path.join(workdir, "keydb.sock")
    conf = os.path.join(workdir, "unix.conf")
    log = os.path.join(workdir, "unix.log")
    with open(conf, "w") as f:
        f.write(
            "port {port}\n"
            "unixsocket {sock}\n"
            "unixsocketperm 700\n"
            "dir {dir}\n"
            "daemonize no\n"
            "server-threads 1\n"
            "save \"\"\n"
            "appendonly no\n"
            "logfile {log}\n".format(port=port, sock=sock_path, dir=workdir, log=log)
        )

    strace = shutil.which("strace")
    strace_log = os.path.join(workdir, "strace.log")
    cmd = [server, conf]
    if strace:
        cmd = [strace, "-f", "-e", "trace=bind,chmod,fchmod,listen", "-o", strace_log, server, conf]

    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_ping(lambda: Resp.unix(sock_path))
        mode = stat.S_IMODE(os.stat(sock_path).st_mode)
        assert mode == 0o700, "expected unixsocket mode 0700, got %o" % mode

        c = Resp.unix(sock_path)
        try:
            assert c.cmd("ping") == "PONG"
        finally:
            c.close()
    finally:
        stop_proc(proc)

    if strace and os.path.exists(strace_log):
        trace = open(strace_log).read()
        pos_bind = trace.find(sock_path)
        pos_chmod = trace.find("chmod(", pos_bind) if pos_bind != -1 else -1
        pos_listen = trace.find("listen(", pos_bind) if pos_bind != -1 else -1
        if pos_bind != -1 and pos_chmod != -1 and pos_listen != -1:
            assert pos_chmod < pos_listen, (
                "CVE-2023-45145 regression: chmod() ran after listen():\n%s" % trace
            )
            print("PASS: CVE-2023-45145 (chmod before listen verified via strace, mode=0700)")
        else:
            print("PASS: CVE-2023-45145 (unixsocket mode=0700 verified; strace trace incomplete)")
    else:
        print("PASS: CVE-2023-45145 (unixsocket mode=0700 verified)")


def test_cve_2025_48367_and_49112(server, workdir, port):
    """Inject transient ECONNABORTED in accept/accept4 via LD_PRELOAD, plus
    exercise setDeferredReply under server-threads 2."""
    gcc = shutil.which("gcc")
    env = os.environ.copy()
    preload_active = False

    if gcc:
        c_src = os.path.join(workdir, "inject_accept.c")
        so_path = os.path.join(workdir, "libinject_accept.so")
        marker = os.path.join(workdir, "injected.txt")
        with open(c_src, "w") as f:
            f.write(
                "#define _GNU_SOURCE\n"
                "#include <dlfcn.h>\n"
                "#include <errno.h>\n"
                "#include <stdatomic.h>\n"
                "#include <stdio.h>\n"
                "#include <sys/socket.h>\n"
                "static atomic_int count = 0;\n"
                "static int should_inject(void) {\n"
                "    int prev = atomic_fetch_add(&count, 1);\n"
                "    if (prev == 1) {\n"
                "        FILE *f = fopen(\"%s\", \"w\");\n"
                "        if (f) { fputs(\"1\", f); fclose(f); }\n"
                "        errno = ECONNABORTED;\n"
                "        return 1;\n"
                "    }\n"
                "    return 0;\n"
                "}\n"
                "int accept(int sockfd, struct sockaddr *addr, socklen_t *addrlen) {\n"
                "    int (*real_accept)(int, struct sockaddr *, socklen_t *) = dlsym(RTLD_NEXT, \"accept\");\n"
                "    if (should_inject()) return -1;\n"
                "    return real_accept(sockfd, addr, addrlen);\n"
                "}\n"
                "int accept4(int sockfd, struct sockaddr *addr, socklen_t *addrlen, int flags) {\n"
                "    int (*real_accept4)(int, struct sockaddr *, socklen_t *, int) = dlsym(RTLD_NEXT, \"accept4\");\n"
                "    if (should_inject()) return -1;\n"
                "    return real_accept4(sockfd, addr, addrlen, flags);\n"
                "}\n" % marker
            )
        subprocess.check_call([gcc, "-shared", "-fPIC", "-O2", c_src, "-o", so_path, "-ldl"])
        env["LD_PRELOAD"] = so_path
        preload_active = True

    conf = os.path.join(workdir, "net.conf")
    log = os.path.join(workdir, "net.log")
    with open(conf, "w") as f:
        f.write(
            "port {port}\n"
            "dir {dir}\n"
            "daemonize no\n"
            "server-threads 2\n"
            "save \"\"\n"
            "appendonly no\n"
            "logfile {log}\n".format(port=port, dir=workdir, log=log)
        )

    proc = subprocess.Popen([server, conf], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_ping(lambda: Resp.tcp(port))
        # Second connection hits the injected ECONNABORTED and must still succeed cleanly
        for _ in range(5):
            c = Resp.tcp(port)
            try:
                assert c.cmd("ping") == "PONG"
            finally:
                c.close()

        # Exercise setDeferredReply (CVE-2025-49112) via large deferred multi-bulk replies
        c = Resp.tcp(port)
        try:
            payload = "X" * 4096
            for i in range(64):
                c.cmd("rpush", "deferred:list", "%03d:%s" % (i, payload))
            items = c.cmd("lrange", "deferred:list", "0", "-1")
            assert len(items) == 64 and items[0].startswith(b"000:") and items[63].startswith(b"063:")
            # Stream XREAD with multiple entries uses addReplyDeferredLen / setDeferredReply
            for i in range(32):
                c.cmd("xadd", "deferred:stream", "*", "f", payload, "idx", str(i))
            res = c.cmd("xread", "streams", "deferred:stream", "0-0")
            assert len(res) == 1 and len(res[0][1]) == 32
        finally:
            c.close()
    finally:
        stop_proc(proc)

    log_txt = open(log, errors="replace").read()
    assert "Accepting client connection:" not in log_txt, (
        "CVE-2025-48367 regression: transient ECONNABORTED logged/aborted accept loop:\n%s" % log_txt
    )
    if preload_active:
        assert os.path.exists(marker), "LD_PRELOAD ECONNABORTED injection did not trigger"
        print("PASS: CVE-2025-48367 (ECONNABORTED accept retry verified via LD_PRELOAD) & CVE-2025-49112")
    else:
        print("PASS: CVE-2025-48367 (gcc absent; smoke only) & CVE-2025-49112")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", required=True, help="path to keydb-server")
    ap.add_argument("--base-port", type=int, default=27401)
    args = ap.parse_args()

    workdir = tempfile.mkdtemp(prefix="keydb-net-sec-")
    try:
        test_cve_2023_45145(args.server, workdir, args.base_port)
        test_cve_2025_48367_and_49112(args.server, workdir, args.base_port + 1)
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
