# Published Preview 27 on Linux

The [Preview 27 release](https://github.com/sanderlingbrowser/sanderling/releases/tag/v0.1.0-preview.27) went live on December 31, 2026 at 20:18 UTC. The Linux x64 archive is 45,804,780 bytes. Its SHA-256 matches the GitHub asset digest and the release's [SHA256SUMS.txt](https://github.com/sanderlingbrowser/sanderling/releases/download/v0.1.0-preview.27/SHA256SUMS.txt).

| Linux executable | Source | Executable SHA-256 | ELF .text SHA-256 |
|---|---|---|---|
| Published package C | [release tag](https://github.com/sanderlingbrowser/sanderling/commit/60d2606b1d9f82caa37f3301f97b9e381631c309) | `06110d72f568674b10eead230aaa4b8e2bbd86a08eb3ceed2af0a52246205a3f` | `3fe2736d558e92ab915b08e6b92453830dff544b0a2055cf450b5ff414a8602c` |
| Rebuild Z | [final main](https://github.com/sanderlingbrowser/sanderling/commit/106361c387ee038aa06339f42010da6879d7ff9a) | `74cb9cd45d327d1bc4073bbc2060239e2449a7147beacb209df47590015401e8` | `02da08a3325b6d21fe2dd74bcdce2c842edad87e9ad36b25cd3c6c4f348a4d59` |

The [source difference](https://github.com/sanderlingbrowser/sanderling/compare/60d2606b1d9f82caa37f3301f97b9e381631c309...106361c387ee038aa06339f42010da6879d7ff9a) consists of documentation and the wiki publishing workflow. Both copies have the same runtime filter lists and extensions README. Their executable code sections differ. The [six-browser comparison](https://github.com/sanderlingbrowser/sanderling/actions/runs/53032646370) uses the distributed executable directly and also measures the rebuild to quantify the effect of that distinction.

[Release inventory and checksums](release-identity.json) · [ELF sections](release-sections.json) · [Pinned benchmark inputs](https://github.com/sanderlingbrowser/sanderling/blob/f96459fac712c45571b5762792c58529e6a30d0d/tools/linux-shipped-preview27.json)
