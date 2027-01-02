# KeyDB 6.3.7 (`ixbtcom/KeyDB`)

> **Disclaimer:** `ixbtcom/KeyDB` is an independent, community-maintained fork of [`Snapchat/KeyDB`](https://github.com/Snapchat/KeyDB) continuing the 6.3.x release line. **This is not an official Snap Inc. / Snapchat release.** Upstream `Snapchat/KeyDB` published its last release (`v6.3.4`) in October 2023 and its last commit in April 2024.

This fork is based on `Snapchat/KeyDB` `main` (`603ebb27f`), which includes `v6.3.4` plus the 12 post-release upstream commits merged through April 2024 (`SWAPDB` multi-client fix, `blocked.cpp` panic diagnostics, 32-bit replication build fix, ARM64 PC fix, macOS `stat64` removal, optional `USE_SYSTEM_*` build flags, RPM script, and README typo fixes).

Latest release: **[`ixbtcom/KeyDB` Releases (latest)](https://github.com/ixbtcom/KeyDB/releases/latest)** | All releases: **[Releases](https://github.com/ixbtcom/KeyDB/releases)** | Documentation site: **[ixbtcom.github.io/KeyDB](https://ixbtcom.github.io/KeyDB/)**

---

## Why this fork?

Production deployments running KeyDB 6.3.4 — especially with `active-replica` / `multi-master` and `server-threads >= 2` — hit deterministic deadlocks, crash loops, silent replication failures, and unpatched security CVEs. This fork ships targeted, regression-tested fixes strictly under permissive open-source licenses (`BSD-3-Clause`, `BSD-2-Clause`, and `MIT`): no Redis 7.4+ (RSALv2 / SSPLv1) code is included.

### Highlights across `6.3.5` – `6.3.7`

- **Active-replica / multi-master stability & partial resync (`6.3.6`, `6.3.7`):**
  - Creates the replication backlog immediately after loading an RDB, preserves the loaded `replid` as the secondary ID up to `repl-offset + 1`, and remembers the master's new ID after `+CONTINUE <id>` (`repl-masters` in RDB), fixing full-resync loops after restarts.
  - Preserves the secondary replication ID across a full copy from a master so returning peers can still perform a partial resync.
  - Fixes `repl_batch_idxStart` assertions and stale `repl_backlog_off` on backlog resize.
  - **`keep-origin-marks` (`6.3.7`):** persists per-origin MVCC replay marks (up to `MAX_MARKS=64`, including the node's own UUID and current MVCC timestamp) in the optional RDB AUX field `repl-replay-marks` so writes are not applied twice after an active-replica restart.
  - **`XREADGROUP ... BLOCK` (`6.3.7`):** defers `handleClientsBlockedOnKeys()` until `FInReplicaReplay()` is false and guards `streamPropagateGroupID()` / `streamPropagateConsumerCreation()` so blocked stream readers woken by a replicated `XADD` propagate `XCLAIM ... LASTID` in order without `XGROUP SETID` echo loops.
- **Critical concurrency & crash fixes (`6.3.5`):**
  - **`clients_timeout_table`:** fixes deterministic leak, use-after-free, and permanent `g_lock` deadlock on early unblock/disconnect (`#928`, `#924`, `#745`).
  - **`m_numexpires` & `BGSAVE` crash-loop:** repairs expire-counter desync in `KEYDB.MVCCRESTORE` (`INVALID_EXPIRE` sentinel), `restoreSnapshot()`, `prepOverwriteForSnapshot()`, `rdbSaveRio()`, and `rdbLoadRio()` (`#743`).
  - **`writeToClient()` infinite loop:** prevents spinning forever under `repl_backlog_lock` when pending replica bytes equal exact `repl_backlog_size`, handles full rings in `resizeReplicationBacklog()`, and guards `repl_lowest_off >= 0` in `trimReplicationBacklog()`.
  - **`redisFork()` vs `AsyncWorkQueue`:** resolves lock-order inversion deadlock (`#883`, `#794`), fixes eviction `replica->lock` temporary-lock race, prevents `close(0)` via `repl_transfer_fd = -1`, copies `MasterSaveInfo::selected_db`, fixes `SET ... KEEPTTL` on expired keys (`#990`), and rejects `DECRBY ... LLONG_MIN` overflow (`#989`).
- **Security backports (`6.3.5`, BSD-3-Clause / MIT / BSD-2-Clause):**
  - **Lua 5.1:** `CVE-2025-49844`, `CVE-2025-46817`, `CVE-2025-46819`, `CVE-2024-31449` (`#905`), `CVE-2024-46981`, `CVE-2022-24834`.
  - **Network & auth:** `CVE-2023-45145`, `CVE-2025-21605`, `CVE-2025-48367`, `CVE-2025-49112`.
  - **Data parsing, `RESTORE` & TLS:** `CVE-2025-32023`, `CVE-2022-36021`, `CVE-2024-31228`, `CVE-2026-25243`, `CVE-2026-63639`, `CVE-2026-56684` / `CVE-2026-81934`.

See [`PATCHES.md`](PATCHES.md) for the complete source commit and license provenance table, and [`CHANGELOG.md`](CHANGELOG.md) for per-release notes.

---

## Upstream pull requests

The core bug fixes from this fork have been submitted upstream to `Snapchat/KeyDB` (all currently open):

| PR | Title |
|---|---|
| [`Snapchat/KeyDB#996`](https://github.com/Snapchat/KeyDB/pull/996) | Fix clients_timeout_table leak, UAF, and deadlock on early unblock |
| [`Snapchat/KeyDB#997`](https://github.com/Snapchat/KeyDB/pull/997) | Repair m_numexpires counter desync in MVCCRESTORE, snapshots, and RDB |
| [`Snapchat/KeyDB#998`](https://github.com/Snapchat/KeyDB/pull/998) | Fix writeToClient() infinite loop on full replication backlog ring and zero-offset trim |
| [`Snapchat/KeyDB#999`](https://github.com/Snapchat/KeyDB/pull/999) | Fix replication batch start index assertion and stale backlog offset on resize |
| [`Snapchat/KeyDB#1000`](https://github.com/Snapchat/KeyDB/pull/1000) | Keep partial resync possible after active-replica restart and full copy |
| [`Snapchat/KeyDB#1001`](https://github.com/Snapchat/KeyDB/pull/1001) | fix(streams): propagate blocked XREADGROUP updates after replica replay |
| [`Snapchat/KeyDB#1002`](https://github.com/Snapchat/KeyDB/pull/1002) | Persist per-origin replay marks across active-replica restart |

---

## Install from `.deb` packages

Prebuilt Ubuntu 22.04 (`jammy`, `amd64`) packages and `SHA256SUMS` are attached to each release on **[GitHub Releases](https://github.com/ixbtcom/KeyDB/releases/latest)**:

- `keydb_6.3.7-1.jammy1+ixbt1_all.deb`
- `keydb-server_6.3.7-1.jammy1+ixbt1_amd64.deb`
- `keydb-tools_6.3.7-1.jammy1+ixbt1_amd64.deb`
- `keydb-sentinel_6.3.7-1.jammy1+ixbt1_amd64.deb`
- `keydb-tools-dbgsym_6.3.7-1.jammy1+ixbt1_amd64.ddeb` (optional debug symbols)
- `SHA256SUMS`

Download all `.deb` files and `SHA256SUMS` from the release page, verify checksums, and install:

```bash
sha256sum -c --ignore-missing SHA256SUMS
sudo apt install ./keydb_*.deb ./keydb-server_*.deb ./keydb-tools_*.deb
```

Add `./keydb-sentinel_*.deb` if you use Sentinel. Binary names (`keydb-server`, `keydb-cli`, `keydb-benchmark`, `keydb-check-rdb`, `keydb-check-aof`), `/etc/keydb/keydb.conf`, systemd units, and package names are unchanged for drop-in upgrades from `6.3.4`.

---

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

Clone tag `6.3.7` and build with TLS and systemd enabled (FLASH disabled):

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

See [`TLS.md`](TLS.md) for configuring TLS connections.

---

## Running tests

Deterministic regression suites covering the fixes in this fork:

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

Cross-version upgrade and mixed-ring tests (when you also have older binaries available):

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

TLS and full Tcl unit/integration suites (matches `.github/workflows/ci.yml`):

```bash
./utils/gen-test-certs.sh
./runtest --clients 1 --tls --single unit/tls --single unit/auth
./runtest --clients 2 \
  --skipunit unit/flash \
  --skipunit integration/replication-psync-flash \
  --skipunit integration/multimaster-psync
```

---

## Upgrade notes

1. **Upgrading from `<= 6.3.5` (including `6.3.4`):** upgrade to **`6.3.6` first**, then to `6.3.7`. Version `6.3.7` removed the transitional `6.3.5 -> 6.3.6` empty full-resync workaround (former `PATCHES.md` row 25).
2. **Upgrading from `6.3.6` to `6.3.7`:** direct rolling upgrades complete with zero full resyncs on healthy peers (`6.3.6+` remembers the new replication ID from `+CONTINUE <id>`). The new `repl-replay-marks` RDB AUX field is safely ignored by older KeyDB versions for mixed-version rings and rollback.
3. **Always pause with `CLIENT PAUSE <ms> ALL`, never `WRITE`:**
   - On an active replica, `CLIENT PAUSE <ms> WRITE` triggers `ASSERTION FAILED '!(areClientsPaused() && ...)'` in `propagate()` as soon as a replicated write arrives from a master.
   - With `server-threads > 1`, `SHUTDOWN` can acknowledge writes arriving after the final RDB save. Run `CLIENT PAUSE <ms> ALL` about half a second before stopping each node (with `<ms>` longer than the final RDB save) so masters wait cleanly and replicas do not fall behind.
4. **Before and after each node restart:** check replication lag, raise `client-output-buffer-limit replica` if your write rate is high, and check `sync_full` in `INFO stats` after each peer reconnects.

For known open issues and limitations (such as full-copy write loss under load and concurrent `XADD *` across multiple masters), see the backlog section of [`PATCHES.md`](PATCHES.md).

---

## Scope of support & key options

- **Tested focus:** Linux (`x86_64`), `active-replica` + `multi-master`, `server-threads >= 2`, Streams + consumer groups, blocking commands, Lua scripting, RDB persistence, and TLS.
- **Not actively maintained here:** FLASH (RocksDB storage provider), AOF, Sentinel, and Redis Cluster mode remain upstream code without active feature development in this fork.
- **Common KeyDB options in `keydb.conf`:**
  - `server-threads N` (default `2`) and `server-thread-affinity [true/false]` — number of server threads serving requests concurrently.
  - `active-replica yes` — enables active-active replication so connected nodes accept reads and writes while syncing.
  - `multi-master-no-forward no` — avoids forwarding `RREPLAY` messages between masters (only safe in a true full mesh).
  - `active-client-balancing yes`, `min-clients-per-thread 50`, `replica-weighting-factor 2` — thread load-balancing controls.
- **Benchmarking:** `keydb-benchmark` is single-threaded; use [`memtier_benchmark`](https://github.com/RedisLabs/memtier_benchmark) for multithreaded throughput testing.

---

## Documentation & license

- [`PATCHES.md`](PATCHES.md) — full patch inventory, upstream references, license provenance, and known backlog.
- [`CHANGELOG.md`](CHANGELOG.md) — detailed release notes for `6.3.5`, `6.3.6`, and `6.3.7`.
- [`00-RELEASENOTES`](00-RELEASENOTES) — concise release urgency summary and historical release notes.
- [`TLS.md`](TLS.md) — TLS setup and usage.
- [`docs/`](docs/README.md) — imported upstream reference documentation snapshot from [`Snapchat/KeyDB-docs`](https://github.com/Snapchat/KeyDB-docs) (`3fef1d17`, licensed under **CC-BY-SA-4.0**, see [`docs/LICENSE`](docs/LICENSE)).
- [`CONDUCT`](CONDUCT) — code of conduct.
- [`COPYING`](COPYING) — **BSD-3-Clause** license (Copyright Salvatore Sanfilippo, John Sully, EQ Alpha Technology Ltd., Snap Inc., and contributors).

Contributions submitted to this repository are licensed under the **BSD-3-Clause** license in [`COPYING`](COPYING).
