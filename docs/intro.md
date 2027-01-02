---
id: intro
sidebar_label: Intro
title: Welcome to KeyDB Reference Docs
slug: /intro
---

:::note Maintained fork (`ixbtcom/KeyDB`)
These reference docs are adapted from the archived upstream [`Snapchat/KeyDB-docs`](https://github.com/Snapchat/KeyDB-docs) (`3fef1d17`, **CC-BY-SA-4.0**, modified from upstream). This site is **not** an official Snap Inc. / Snapchat website.

For what changed in **`ixbtcom/KeyDB` 6.3.5 – 6.3.7**, installation packages, and upgrade instructions, start with:
- [Overview & Why this fork](/fork/)
- [Install KeyDB 6.3.7 (.deb & source)](/fork/install/)
- [Upgrade Notes (`CLIENT PAUSE ... ALL`)](/fork/upgrade/)
- [Changes & Upstream PRs](/fork/changes/)
:::

**KeyDB** is a high-performance, multithreaded fork of Redis offering Active Replication, MVCC non-blocking queries, subkey expires, and full Redis protocol compatibility.

## Recommended Reading

### Background & Compatibility
- [About KeyDB](/docs/about/) — Project history and architecture overview (upstream reference)
- [Compatibility with Redis](/docs/compatibility/) — Protocol, client library, and module compatibility
- [Source code (`ixbtcom/KeyDB`)](https://github.com/ixbtcom/KeyDB) — Maintained 6.3.x fork repository
- [Upstream `Snapchat/KeyDB`](https://github.com/Snapchat/KeyDB) — Historical upstream repository (last release `v6.3.4`)

### Install & Operate
- [Install `ixbtcom/KeyDB` 6.3.7](/fork/install/) — Prebuilt Ubuntu 22.04 `.deb` packages and source build
- [Build from Source](/docs/build/) — Upstream build notes
- [Your First Command](/docs/first-test/) — Connecting to KeyDB
- [Using `keydb-cli`](/docs/keydbcli/) — Command-line client reference
- [Commands](/docs/commands/) — Full command reference

### Core Concepts
- [Data Types](/docs/data-types-intro/) — Strings, lists, hashes, sets, sorted sets
- [Streams](/docs/streams-intro/), [Pub/Sub](/docs/pubsub/), and [Transactions](/docs/transactions/)
- [Conventional Replication](/docs/replication/), [Active Replication](/docs/active-rep/), and [Multi-Master](/docs/multi-master/)
- [Cluster Mode](/docs/cluster-spec/) — Sharded datasets
- [Persistence](/docs/persistence/) — RDB and AOF persistence
- [Security](/docs/security/), [TLS Encryption](/docs/encryption/), and [ACLs](/docs/acl/)

### Tuning & Clients
- [`keydb.conf`](/docs/config-file/) — Configuration file options
- [Benchmarking](/docs/benchmarking/) — Throughput and latency testing
- [Client Handling](/docs/clients/) — How KeyDB handles client connections
