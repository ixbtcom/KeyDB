# KeyDB Reference Documentation (`docs/`)

This directory contains the documentation served by the Docusaurus site at **https://ixbtcom.github.io/KeyDB/** (configured in [`../website/`](../website/)), adapted from upstream [`Snapchat/KeyDB-docs`](https://github.com/Snapchat/KeyDB-docs) so it can be maintained alongside this fork.

## Provenance

- **Source repository:** `https://github.com/Snapchat/KeyDB-docs` (`master` branch)
- **Base upstream commit:** `3fef1d1717dadc8aae7d7e5ed2810072ed2f9a6e` (`2023-01-25 11:57:59 -0500`, `address issues #54 & #57`)
- **Imported files:** 72 `.md`/`.mdx` documentation files plus `LICENSE` (this `README.md` and `LICENSE` are excluded from the built Docusaurus docs).

## License

The documentation files in this directory are licensed under the **Creative Commons Attribution-ShareAlike 4.0 International Public License (CC-BY-SA-4.0)**. See [`LICENSE`](LICENSE) for the full text.

- Copyright (c) 2009-2014 Salvatore Sanfilippo
- Copyright (c) 2020-2021 EQ Alpha Technology Ltd.
- Copyright (c) 2021 Snap Inc.
- Modifications maintained by `ixbtcom/KeyDB` contributors.

This license applies only to `docs/`. The KeyDB server source code in the rest of this repository remains under the **BSD-3-Clause** license in [`../COPYING`](../COPYING).

## Local build (Docusaurus)

Requires Node.js >= 20 (CI uses Node 22):

```bash
cd website
npm ci
npm run build        # production build with strict broken-link & markdown checks
npm run serve        # preview locally at http://localhost:3000/KeyDB/
```

For live-reload editing:

```bash
cd website
npm start
```

## Pulling updates from `Snapchat/KeyDB-docs`

`Snapchat/KeyDB-docs` has been inactive since `3fef1d17` (January 2023). If upstream commits appear later, merge them selectively on top of our modifications instead of overwriting `docs/`:

```bash
git clone --filter=blob:none https://github.com/Snapchat/KeyDB-docs.git /tmp/upstream-keydb-docs
git -C /tmp/upstream-keydb-docs diff 3fef1d1717dadc8aae7d7e5ed2810072ed2f9a6e..HEAD -- docs/ > /tmp/keydb-docs-delta.patch
git apply --3way --directory=. /tmp/keydb-docs-delta.patch
```

Review conflicts carefully (especially `docs/intro.md`, `docs/download.mdx`, and legacy-channel admonition banners), update the base commit SHA in this file and `website/docusaurus.config.js`, and verify `cd website && npm run build` passes with zero broken links.

## Fork documentation & release notes

For current `ixbtcom/KeyDB` 6.3.x installation instructions, patch inventory, release notes, and upgrade guidance, see:

- [`../README.md`](../README.md)
- [`../PATCHES.md`](../PATCHES.md)
- [`../CHANGELOG.md`](../CHANGELOG.md)
- [`../00-RELEASENOTES`](../00-RELEASENOTES)
