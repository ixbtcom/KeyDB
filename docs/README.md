# KeyDB Reference Documentation (`docs/`)

This directory contains an imported copy of the upstream KeyDB documentation from [`Snapchat/KeyDB-docs`](https://github.com/Snapchat/KeyDB-docs) so it can be preserved, referenced, and updated alongside this fork.

## Provenance

- **Source repository:** `https://github.com/Snapchat/KeyDB-docs` (`master` branch)
- **Imported commit:** `3fef1d1717dadc8aae7d7e5ed2810072ed2f9a6e` (`2023-01-25 11:57:59 -0500`, `address issues #54 & #57`)
- **Imported path:** `docs/` (72 files, ~1.5 MB) plus `LICENSE`

## License

The documentation files in this directory are licensed under the **Creative Commons Attribution-ShareAlike 4.0 International Public License (CC-BY-SA-4.0)**. See [`LICENSE`](LICENSE) for the full text.

- Copyright (c) 2009-2014 Salvatore Sanfilippo
- Copyright (c) 2020-2021 EQ Alpha Technology Ltd.
- Copyright (c) 2021 Snap Inc.

This license applies only to `docs/`. The KeyDB server source code in the rest of this repository remains under the **BSD-3-Clause** license in [`../COPYING`](../COPYING).

## Notes

- This is a verbatim snapshot of the archived upstream Docusaurus documentation (`docs.keydb.dev`). Some pages still contain Docusaurus `/img/...` asset paths (the upstream `KeyDB-docs` repository does not ship image assets) and `/docs/...` site routes, and `download.mdx` uses Docusaurus MDX syntax.
- For current `ixbtcom/KeyDB` 6.3.x installation instructions, patch inventory, release notes, and upgrade guidance, see:
  - [`../README.md`](../README.md)
  - [`../PATCHES.md`](../PATCHES.md)
  - [`../CHANGELOG.md`](../CHANGELOG.md)
  - [`../00-RELEASENOTES`](../00-RELEASENOTES)
