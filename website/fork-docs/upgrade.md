---
id: upgrade
title: Upgrade Notes
sidebar_label: Upgrade Notes
---

## Upgrade path

1. **From `<= 6.3.5` (including `6.3.4`):** upgrade to **`6.3.6` first**, then to **`6.3.7`**.
   Version `6.3.7` removed the transitional `6.3.5 -> 6.3.6` empty full-resync workaround (former `PATCHES.md` row 25).
2. **From `6.3.6` to `6.3.7`:** direct rolling upgrades complete with zero full resyncs on healthy peers because `6.3.6+` remembers the new replication ID from `+CONTINUE <id>`.
3. **Rollback & mixed-version RDB compatibility:** `6.3.7` adds an optional RDB AUX field (`repl-replay-marks`) that older KeyDB versions safely ignore.

## Always use `CLIENT PAUSE <ms> ALL` — never `WRITE`

:::danger Never run `CLIENT PAUSE <ms> WRITE` on an active replica
On an active replica, `CLIENT PAUSE <ms> WRITE` triggers `ASSERTION FAILED '!(areClientsPaused() && ...)'` in `propagate()` as soon as a replicated write arrives from a master. Always use **`ALL`**.
:::

With `server-threads > 1`, `SHUTDOWN` can acknowledge writes that arrive after the final RDB save and leave a replica slightly behind the RDB. Before stopping each node:

1. Check replication lag and raise `client-output-buffer-limit replica` if your write rate is high.
2. Run `CLIENT PAUSE <ms> ALL` about half a second before stopping the node (with `<ms>` longer than the final RDB save).
3. Restart the node with the new binary.
4. Check `sync_full` in `INFO stats` after every peer reconnects before moving to the next node.

## Known open issues

For known upstream limitations intentionally kept out of `6.3.7` (such as full-copy write loss under load and concurrent `XADD *` to the same stream across multiple masters), see the **Backlog after 6.3.7** section in [`PATCHES.md`](https://github.com/ixbtcom/KeyDB/blob/main/PATCHES.md).
