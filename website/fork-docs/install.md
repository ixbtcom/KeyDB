---
id: install
title: Install KeyDB 6.3.7
sidebar_label: Install 6.3.7
---

Prebuilt packages and source builds for the maintained **`ixbtcom/KeyDB`** fork are distributed exclusively through [GitHub Releases](https://github.com/ixbtcom/KeyDB/releases/latest) — **not** through legacy Snapchat / EQ Alpha PPAs, RPM repos, or Docker images.

## Install from `.deb` packages (Ubuntu 22.04 `amd64`)

Each release on [`ixbtcom/KeyDB` Releases](https://github.com/ixbtcom/KeyDB/releases/latest) attaches:

- `keydb_6.3.7-1.jammy1+ixbt1_all.deb`
- `keydb-server_6.3.7-1.jammy1+ixbt1_amd64.deb`
- `keydb-tools_6.3.7-1.jammy1+ixbt1_amd64.deb`
- `keydb-sentinel_6.3.7-1.jammy1+ixbt1_amd64.deb`
- `keydb-tools-dbgsym_6.3.7-1.jammy1+ixbt1_amd64.ddeb` (optional debug symbols)
- `SHA256SUMS`

Verify checksums and install:

```bash
sha256sum -c --ignore-missing SHA256SUMS
sudo apt install ./keydb_*.deb ./keydb-server_*.deb ./keydb-tools_*.deb
```

Add `./keydb-sentinel_*.deb` if you use Sentinel. Binary names, `/etc/keydb/keydb.conf`, systemd units, and package names are unchanged for drop-in upgrades from `6.3.4`.

## Build from source

Install build and test dependencies (Ubuntu/Debian):

```bash
sudo apt-get update
sudo apt-get install -y --no-install-recommends \
  build-essential pkg-config libsystemd-dev tcl tcl-dev tcl-tls \
  uuid-dev libcurl4-openssl-dev nasm autotools-dev autoconf \
  libjemalloc-dev libssl-dev libsnappy-dev zlib1g-dev libbz2-dev \
  liblz4-dev libzstd-dev python3 strace
```

Clone tag `6.3.7` and compile with TLS and systemd enabled (FLASH disabled):

```bash
git clone --branch 6.3.7 https://github.com/ixbtcom/KeyDB.git
cd KeyDB
make -j"$(nproc)" ENABLE_FLASH=no BUILD_TLS=yes USE_SYSTEMD=yes
./src/keydb-server --version
```

Optional build/install flags:

- `sudo make install` (or `make PREFIX=/opt/keydb install`) — installs binaries into `/usr/local/bin`.
- `make distclean` — cleans vendored dependencies (`jemalloc`, `lua`, `hiredis`, `linenoise`) before rebuilding with changed options.
- `make MALLOC=libc` — builds against libc malloc instead of the default `jemalloc` on Linux.
- `make BUILD_TLS=no` — builds without TLS support.
- `make ENABLE_FLASH=yes` — builds experimental FLASH storage (requires `git submodule update --init` for `deps/rocksdb`; not actively maintained in this fork).

## Running regression tests

```bash
python3 tests/regression/repro_expires.py --server ./src/keydb-server
python3 tests/regression/repro_timeout_table_uaf.py --server ./src/keydb-server
python3 tests/regression/test_net_security.py --server ./src/keydb-server
python3 tests/regression/repro_repl_backlog_full_ring.py --server ./src/keydb-server
python3 tests/regression/repro_backlog_batch_index.py --server ./src/keydb-server
python3 tests/regression/repro_restart_backlog_psync.py --server ./src/keydb-server --ring
python3 tests/regression/repro_xreadgroup_block.py --server ./src/keydb-server
python3 tests/regression/repro_restart_duplicates.py --server ./src/keydb-server
```

Full TLS and Tcl suites (matches `.github/workflows/ci.yml`):

```bash
./utils/gen-test-certs.sh
./runtest --clients 1 --tls --single unit/tls --single unit/auth
./runtest --clients 2 \
  --skipunit unit/flash \
  --skipunit integration/replication-psync-flash \
  --skipunit integration/multimaster-psync
```

Cross-version rolling-upgrade and mixed-ring checks:

```bash
python3 tests/regression/test_rolling_upgrade.py \
  --new-server ./src/keydb-server \
  --node node1=/path/to/keydb-6.3.6 \
  --node node2=/path/to/keydb-6.3.6 \
  --node node3=/path/to/keydb-6.3.6

python3 tests/regression/test_compat_multimaster.py \
  --old-server /path/to/keydb-6.3.4 \
  --new-server ./src/keydb-server
```
