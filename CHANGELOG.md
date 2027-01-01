# Changelog

All notable changes to the `ixbtcom/KeyDB` fork (maintained continuation of KeyDB 6.3.x) are documented in this file.

> **Disclaimer:** `ixbtcom/KeyDB` is an independent community-maintained fork based on `Snapchat/KeyDB` `v6.3.4` (`main` `603ebb27f`). It is **not** an official Snap Inc. / Snapchat release.

## [6.3.7] - 2027-01-01

### Fixed
- **Blocked `XREADGROUP` replication in active-replica mode (MR !3, `PATCHES.md` row 26):** Deferred `handleClientsBlockedOnKeys()` in `processCommand()` until `FInReplicaReplay()` is false (after `replicaReplayCommand()` forwards `RREPLAY` and pops `s_pstate`). Blocked `XREADGROUP ... BLOCK` readers woken by a replicated `XADD` now propagate `XCLAIM ... LASTID` (both PEL entries and `last-delivered-id`) strictly after the `XADD`, and `streamPropagateGroupID()` / `streamPropagateConsumerCreation()` return early under `FInReplicaReplay()` to avoid `XGROUP SETID` echo loops on missing entries. Also orders NOACK `XGROUP CREATECONSUMER`/`SETID` and `BLPOP`/`BZPOPMIN` pops strictly after the origin `RREPLAY` write.
- **Duplicate writes after an active-replica restart (MR !5, `PATCHES.md` row 27):** Persists per-origin MVCC replay marks (up to `MAX_MARKS=64`, including the node's own UUID and current MVCC timestamp) in the RDB AUX field `repl-replay-marks` when `fActiveReplica` is enabled. On startup, `repl-replay-marks` is loaded only when `!(rdbflags & RDBFLAGS_REPLICATION)` so a full copy from another master never overwrites local origin marks. Older KeyDB versions ignore the unknown AUX field.

### Removed
- **Transitional `6.3.5 -> 6.3.6` empty full-resync workaround (MR !4, former `PATCHES.md` row 25):** Removed the `CONFIG GET repl-diskless-load` handshake and empty `+FULLRESYNC` path that existed only for replicas up to `6.3.5` ignoring the new replication ID in `+CONTINUE <id>`. The core `6.3.6` partial-resync-after-restart changes (`repl-masters`, `replid2`, backlog created right after RDB load) remain intact.

### Compatibility & Packaging
- Server version bumped to `6.3.7` (`KEYDB_VERSION_NUM 0x00060307`).
- Adds optional RDB AUX field `repl-replay-marks` (ignored by older KeyDB versions for mixed-version rings and rollback).
- Direct rolling upgrades without full copies require `6.3.6` or newer on peers (the `6.3.5 -> 6.3.6` transitional workaround has been removed).

## [6.3.6] - 2026-12-29

### Fixed
- **Full resync loop after a restart (active-replica):** The replication backlog is created right after the RDB is loaded. A replica that returned before the node's own PSYNC used to get "lack of backlog" and a full resync although it asked for exactly the next byte. The loaded replid is kept as the secondary ID up to the loaded offset, so a replica that is ahead of a stale RDB is still refused.
- **Master replication ID after `+CONTINUE <id>` (active-replica):** The new ID is remembered for later PSYNCs and saved in the RDB; the node's own secondary ID is no longer overwritten with it.
- **Server abort on a full backlog without replicas:** `ASSERTION FAILED 'repl_batch_idxStart != repl_backlog_idx'` when one replication batch was exactly a multiple of the backlog size, or when `CONFIG SET repl-backlog-size` ran in the same batch as a write. The start index of the batch now moves together with its offset.
- **First backlog offset after a resize:** a PSYNC right after `CONFIG SET repl-backlog-size` or an automatic trim could be accepted for dropped bytes and refused for the next byte.
- **Full copies one after another (active-replica):** a node that took a full copy no longer forgets its previous ID, so replicas that return later can continue with a partial resync.
- **Fewer full copies during a rolling upgrade (active-replica):** an active replica of version `6.3.x` up to `6.3.5` that asks for exactly the next byte after a restart gets the new replication ID in `+FULLRESYNC` with an empty RDB, followed by the stream. It used to ignore the ID in `+CONTINUE` and to need a full copy after its next reconnect.

### Compatibility & Packaging
- Server version bumped to `6.3.6` (`KEYDB_VERSION_NUM 0x00060306`). The RDB format is unchanged. The replication handshake has two additions, both ignored by older nodes: `REPLCONF capa remembers-new-id`, and `CONFIG GET repl-diskless-load`, which an active replica sends to its masters when it has started from an RDB.

### Upgrade note
- A `6.3.x` replica up to `6.3.5` does not remember the new ID. An upgraded node gives it the ID with an empty full copy (`Full resync from master` in the log of the replica, no `sync_full` on the node). This works only if the replica had received everything up to the final RDB of the restarted node. A replica that was behind by a single byte needs a real full copy; the old version does not wait for it at `SHUTDOWN`. So check the replication lag and run `CLIENT PAUSE <ms> ALL` half a second before you stop a node (`ALL`, a `WRITE` pause aborts an active replica; `<ms>` longer than the final save). It also needs a mesh (the replica is a master of the node too), the right to run `CONFIG GET` on it, and `repl-diskless-load` other than `swapdb` there. The restarted node must finish its own handshake with that replica within 10 s after it has loaded its RDB, until then the replica gets `-LOADING` and retries. Otherwise the replica resumes as before and its next reconnect takes a full copy. Check `sync_full` after every node. Raise `client-output-buffer-limit replica` before the upgrade.
- A full copy under write load loses replicated writes on the node that loads it, and no setting avoids that (`PATCHES.md`, backlog item 7). `tests/regression/test_rolling_upgrade.py` shows what each upgrade step costs.

## [6.3.5] - 2026-12-27

### Upgrade Urgency
**CRITICAL / SECURITY** — Fixes deterministic server hangs/deadlocks, BGSAVE crash-loops in `active-replica` / `multi-master` deployments, and multiple high/critical security vulnerabilities (all backported strictly from BSD-3 / MIT sources). Fully RDB- and replication-protocol compatible with KeyDB `6.3.4` for rolling upgrades and rollbacks.

### Stability & Concurrency Fixes
- **Blocking timeout table UAF & deadlock (`#928`, `#924`, `#745`):** Fixed `unblockClient()` zeroing `c->bpop.timeout` before `removeClientFromTimeoutTable()`, which leaked dangling `client*` pointers into `clients_timeout_table` and caused permanent `g_lock` deadlocks or `fastlock_panic` crashes under both `server-threads 1` and `server-threads >= 2`. Added defensive cleanup in `blockClient()`, `freeClient()`, `removeClientFromTimeoutTable()`, and `handleBlockedClientsTimeout()`.
- **Fork vs. `AsyncWorkQueue` deadlock (`#883`, `#794`):** Fixed lock-order inversion between `AsyncWorkQueue::m_mutex` and `g_forkLock` (`aeThreadOnline()`) during `BGSAVE` / `BGREWRITEAOF` / full-sync forks.
- **Expired-keys counter & BGSAVE crash-loop (`#743`):** Fixed `KEYDB.MVCCRESTORE` treating `INVALID_EXPIRE` (`LLONG_MAX`) as a real TTL, fixed `restoreSnapshot()` not restoring `m_numexpires`, decremented `m_numexpires` when `prepOverwriteForSnapshot()` tombstones an expiring key, replaced the aborting `serverAssert(ckeysExpired == db->expireSize())` in `rdbSaveRio()` with warning + deferred parent recount, and added automatic expire counter repair on `rdbLoadRio()`.
- **Eviction replica lock race:** Fixed unnamed temporary `std::unique_lock<fastlock>(replica->lock)` in `freeMemoryGetNotCountedMemory()`.
- **Replication backlog full-ring spin deadlock:** Fixed `writeToClient()` (`repl_end_idx >= repl_curr_idx`) calling `connWrite(..., 0)` and spinning forever holding `repl_backlog_lock` and `c->lock` when a replica had exact `repl_backlog_size` bytes pending, added matching full-ring guard in `resizeReplicationBacklog()`, and fixed `trimReplicationBacklog()` checking `repl_lowest_off > 0` instead of `>= 0` (which prematurely shrank active backlogs after an empty-DB sync at offset `0`).
- **Replication fd 0 close bug:** Initialized `master->repl_transfer_fd = -1` in `initMasterInfo()` and prevented double-close of `dfd` on early `syncWithMaster()` failure.
- **Active-replica RDB metadata:** Copied `selected_db` in `MasterSaveInfo` copy constructor and assignment operator.
- **String & expire correctness:** Fixed `SET ... KEEPTTL` preserving dead TTLs on logically expired keys (`#990`) and rejected `DECRBY ... LLONG_MIN` signed overflow (`#989`).
- **Upstream post-`v6.3.4` commits:** Includes all 12 commits merged into `Snapchat/KeyDB` `main` after `v6.3.4` (including multi-client `SWAPDB` fixes, `blocked.cpp` panic diagnostics, 32-bit replication build fix, ARM64 PC fix, macOS `stat64` removal, and `USE_SYSTEM_*` build options).

### Security Fixes (BSD-3 / MIT Provenance)
- **Lua 5.1 runtime:** Fixed `CVE-2025-49844` (parser chunk-name GC UAF), `CVE-2025-46817` (`unpack` integer overflow & `luaH_getnum` `INT_MIN` bounds check), `CVE-2025-46819` (lexer long-string separator overflow & uninitialized `ls->t.token`), `CVE-2024-31449` / `#905` (`bit.tohex` `INT32_MIN` stack buffer overflow), `CVE-2024-46981` (full GC before `lua_close()` on `SCRIPT FLUSH`), and `CVE-2022-24834` (`cjson`/`cmsgpack`/`strbuf` integer/heap overflows).
- **Networking & auth:** Fixed `CVE-2023-45145` (Unix socket `chmod()` before `listen()`), `CVE-2025-21605` (1 KiB output buffer cap for never-authenticated clients with KeyDB `replyAsync` support), `CVE-2025-48367` (retry transient per-connection `accept()` errors), and `CVE-2025-49112` (`setDeferredReply()` unsigned subtraction hardening).
- **Data parsing & RDB `RESTORE`:** Fixed `CVE-2025-32023` (HyperLogLog sparse run-length overflow + truncated `XZERO` validation), `CVE-2022-36021` & `CVE-2024-31228` (glob matching exponential backtracking & recursion depth limit), `CVE-2026-25243` + Valkey PR `#3920` (malformed `RESTORE` zipmap length/overflow validation, zipmap/stream double-frees, and KeyDB `sds` `SDS_SSIZE_MAX` guard), and `CVE-2026-63639` (reject stream RDBs with shared NACKs across consumers).
- **TLS:** Fixed `CVE-2026-56684` / `CVE-2026-81934` (`tlsProcessPendingData()` iterator UAF when `CLIENT KILL` closes another pending TLS connection).

### Compatibility & Packaging
- Server version bumped to `6.3.5` (`KEYDB_VERSION_NUM 0x00060305`).
- Binary names (`keydb-server`, `keydb-cli`, `keydb-benchmark`, `keydb-check-rdb`, `keydb-check-aof`), configuration paths (`/etc/keydb/keydb.conf`), systemd unit, and Debian package names (`keydb`, `keydb-server`, `keydb-tools`, `keydb-sentinel`) are unchanged for drop-in upgrades from `6.3.4`.
- Full patch provenance is documented in [`PATCHES.md`](PATCHES.md).
