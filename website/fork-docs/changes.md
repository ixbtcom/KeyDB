---
id: changes
title: Releases, Security Backports & Upstream PRs
sidebar_label: Changes & Upstream PRs
---

Full source commits and license provenance live in [`PATCHES.md`](https://github.com/ixbtcom/KeyDB/blob/main/PATCHES.md) and [`CHANGELOG.md`](https://github.com/ixbtcom/KeyDB/blob/main/CHANGELOG.md).

## Release highlights

### `6.3.7` (2027-01-01)
- Blocked `XREADGROUP ... BLOCK` propagation after replica replay (`handleClientsBlockedOnKeys()` deferred out of `FInReplicaReplay()`, echo-loop guards in `streamPropagateGroupID()` and `streamPropagateConsumerCreation()`).
- Persists per-origin MVCC replay marks (`repl-replay-marks` RDB AUX field) across active-replica restarts to avoid duplicate writes.
- Removed the transitional `6.3.5 -> 6.3.6` empty full-resync workaround.

### `6.3.6` (2026-12-29)
- Creates the replication backlog immediately after RDB load, preserving the loaded `replid` as secondary ID up to `repl-offset + 1`.
- Remembers a master's new replication ID after `+CONTINUE <id>` (`repl-masters` in RDB) instead of overwriting the node's own secondary ID.
- Moves `repl_batch_idxStart` with `repl_batch_offStart` and updates `repl_backlog_off` on backlog resize.
- Keeps the secondary ID across consecutive full copies.

### `6.3.5` (2026-12-27)
- Includes all 12 post-`v6.3.4` commits from `Snapchat/KeyDB` `main` (`603ebb27f`).
- Fixes `clients_timeout_table` leak/UAF/`g_lock` deadlock (`#928`, `#924`, `#745`), `redisFork()` vs `AsyncWorkQueue` deadlock (`#883`, `#794`), `m_numexpires` / `BGSAVE` crash-loop (`#743`), `writeToClient()` full-ring spin deadlock, `trimReplicationBacklog()` zero-offset guard, eviction `replica->lock`, `repl_transfer_fd = -1`, `MasterSaveInfo::selected_db`, `SET ... KEEPTTL` (`#990`), and `DECRBY LLONG_MIN` (`#989`).
- Security backports (strictly `BSD-3-Clause` / `BSD-2-Clause` / `MIT`):
  - **Lua 5.1:** `CVE-2025-49844`, `CVE-2025-46817`, `CVE-2025-46819`, `CVE-2024-31449` (`#905`), `CVE-2024-46981`, `CVE-2022-24834`.
  - **Network & auth:** `CVE-2023-45145`, `CVE-2025-21605`, `CVE-2025-48367`, `CVE-2025-49112`.
  - **Data parsing, `RESTORE` & TLS:** `CVE-2025-32023`, `CVE-2022-36021`, `CVE-2024-31228`, `CVE-2026-25243`, `CVE-2026-63639`, `CVE-2026-56684` / `CVE-2026-81934`.

## Open upstream pull requests (`Snapchat/KeyDB`)

| PR | Title |
|---|---|
| [`Snapchat/KeyDB#996`](https://github.com/Snapchat/KeyDB/pull/996) | Fix clients_timeout_table leak, UAF, and deadlock on early unblock |
| [`Snapchat/KeyDB#997`](https://github.com/Snapchat/KeyDB/pull/997) | Repair m_numexpires counter desync in MVCCRESTORE, snapshots, and RDB |
| [`Snapchat/KeyDB#998`](https://github.com/Snapchat/KeyDB/pull/998) | Fix writeToClient() infinite loop on full replication backlog ring and zero-offset trim |
| [`Snapchat/KeyDB#999`](https://github.com/Snapchat/KeyDB/pull/999) | Fix replication batch start index assertion and stale backlog offset on resize |
| [`Snapchat/KeyDB#1000`](https://github.com/Snapchat/KeyDB/pull/1000) | Keep partial resync possible after active-replica restart and full copy |
| [`Snapchat/KeyDB#1001`](https://github.com/Snapchat/KeyDB/pull/1001) | fix(streams): propagate blocked XREADGROUP updates after replica replay |
| [`Snapchat/KeyDB#1002`](https://github.com/Snapchat/KeyDB/pull/1002) | Persist per-origin replay marks across active-replica restart |
