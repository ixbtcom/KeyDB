---
id: overview
title: About the ixbtcom/KeyDB Fork
sidebar_label: Overview & Why this fork
slug: /
---

:::warning Not an official Snap Inc. / Snapchat site
**`ixbtcom/KeyDB`** is an independent, community-maintained fork of [`Snapchat/KeyDB`](https://github.com/Snapchat/KeyDB) continuing the 6.3.x release line. Upstream `Snapchat/KeyDB` published its last release (`v6.3.4`) in October 2023 and its last commit in April 2024.
:::

This fork is based on `Snapchat/KeyDB` `main` (`603ebb27f`), which includes tag `v6.3.4` plus the 12 post-release upstream commits merged through April 2024.

- **Latest release:** [`ixbtcom/KeyDB` 6.3.7 on GitHub Releases](https://github.com/ixbtcom/KeyDB/releases/latest)
- **Full patch inventory & provenance:** [`PATCHES.md`](https://github.com/ixbtcom/KeyDB/blob/main/PATCHES.md)
- **Per-release notes:** [`CHANGELOG.md`](https://github.com/ixbtcom/KeyDB/blob/main/CHANGELOG.md)
- **Release urgency summary:** [`00-RELEASENOTES`](https://github.com/ixbtcom/KeyDB/blob/main/00-RELEASENOTES)

## Why this fork?

Production deployments running KeyDB 6.3.4 — especially with `active-replica` / `multi-master` and `server-threads >= 2` — encounter deterministic deadlocks, crash loops, silent replication issues, and unpatched security vulnerabilities. This fork ships targeted, regression-tested fixes strictly under permissive licenses (`BSD-3-Clause`, `BSD-2-Clause`, and `MIT`). **No Redis 7.4+ (RSALv2 / SSPLv1) code is included.**

### Key fixes across `6.3.5` – `6.3.7`

- **Active-replica partial resync & restarts (`6.3.6`, `6.3.7`):** creates the replication backlog immediately after RDB load, keeps the loaded `replid` as secondary ID, persists master IDs after `+CONTINUE <id>` (`repl-masters`), preserves secondary IDs across full copies, and fixes backlog batch index and resize offset bugs.
- **No duplicate writes after restart (`6.3.7`):** persists per-origin MVCC replay marks (`repl-replay-marks` RDB AUX field, up to `MAX_MARKS=64`) when `active-replica` is enabled.
- **Blocked `XREADGROUP` replication (`6.3.7`):** defers `handleClientsBlockedOnKeys()` until `FInReplicaReplay()` is false and guards `streamPropagateGroupID()` / `streamPropagateConsumerCreation()` to prevent `XGROUP SETID` echo loops.
- **Deadlock & crash fixes (`6.3.5`):** `clients_timeout_table` leak/UAF/`g_lock` deadlock (`#928`, `#924`, `#745`), `redisFork()` vs `AsyncWorkQueue` deadlock (`#883`, `#794`), `m_numexpires` / `BGSAVE` crash-loop (`#743`), `writeToClient()` full-ring spin deadlock, `trimReplicationBacklog()` zero-offset guard, eviction `replica->lock`, `repl_transfer_fd = -1`, `MasterSaveInfo::selected_db`, `SET ... KEEPTTL` (`#990`), and `DECRBY LLONG_MIN` (`#989`).
- **Security backports (`6.3.5`):** 16+ CVEs across Lua 5.1, networking/auth, HyperLogLog, glob matching, RDB `RESTORE`, and TLS from BSD-3 / MIT sources.

## Scope of support & compatibility

- **Drop-in replacement for KeyDB 6.3.4:** binary names (`keydb-server`, `keydb-cli`, `keydb-benchmark`, `keydb-check-rdb`, `keydb-check-aof`), `/etc/keydb/keydb.conf`, systemd units, and Debian package names (`keydb-*`) are unchanged.
- **Tested focus:** Linux (`x86_64`), `active-replica` + `multi-master`, `server-threads >= 2`, Streams + consumer groups, blocking commands, Lua scripting, RDB persistence, and TLS (`BUILD_TLS=yes USE_SYSTEMD=yes ENABLE_FLASH=no`).
- **Not actively maintained here:** FLASH (RocksDB storage provider), AOF, Sentinel, and Redis Cluster mode remain upstream code without active feature development in this fork.

## Licensing

- **Server source code:** **BSD-3-Clause** — see [`COPYING`](https://github.com/ixbtcom/KeyDB/blob/main/COPYING).
- **Documentation (`docs/`):** **CC-BY-SA-4.0** — adapted from [`Snapchat/KeyDB-docs`](https://github.com/Snapchat/KeyDB-docs) (`3fef1d17`, modified from upstream), see [`docs/LICENSE`](https://github.com/ixbtcom/KeyDB/blob/main/docs/LICENSE).

## Legacy upstream channel pages

Historical pages imported from `Snapchat/KeyDB-docs` describing Snap Inc. / EQ Alpha distribution channels (`download`, `ppa-deb`, `rpm`, `docker-*`, `support`, `coming-soon`, `open-source-getting-started`, `ami`) are intentionally **removed from the navigation menu** and marked with warning banners. Use [Install 6.3.7](/fork/install/) for `ixbtcom/KeyDB` packages and source builds.
