# bible-cuv-mcp

**A Chinese Union Version (CUV) Bible MCP server** — add a complete Chinese
Bible to your product: the full CUV text as an interface, built for developers
and content teams making Bible apps, church websites, and AI Bible-study
products. Two ways to use it: self-host locally (offline, zero dependencies),
or connect to the hosted endpoint (zero install — one URL and you're in).

[中文](README.md)

[![Ezra-Zhao/bible-cuv-mcp MCP server](https://glama.ai/mcp/servers/Ezra-Zhao/bible-cuv-mcp/badges/score.svg)](https://glama.ai/mcp/servers/Ezra-Zhao/bible-cuv-mcp)

[![GitHub stars](https://img.shields.io/github/stars/Ezra-Zhao/bible-cuv-mcp?style=social)](https://github.com/Ezra-Zhao/bible-cuv-mcp/stargazers) [![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE) ![Python](https://img.shields.io/badge/python-%3E%3D3.9-blue)

> **About the base text (please read first)**
> The verses come from [bible-cuv-dataset](https://github.com/Ezra-Zhao/bible-cuv-dataset).
> The base text is the **1919 Chinese Union Version translation, in the
> Bible Society electronic edition's glyph forms** — the 1919 translation
> with the normalized glyphs of the widely circulated electronic edition.
> It is not a character-for-character reproduction of the 1919 print
> edition, nor the 1988 New Punctuation edition. All known deviations are
> documented in the dataset repo's DEVIATIONS.md.

## What you can do with it

- **Passage lookup inside Bible apps**: a reader opens any book and chapter
  and the text is simply there; a keyword search lists every hit across the
  whole Bible — no scripture database to maintain, and the base text's
  provenance is documented, not hand-waved.
- **Verse of the day on church websites**: `verse_of_the_day` picks
  deterministically by date — the same verse on every machine on the same
  day, so the website, the newsletter, and the group message agree without
  anyone scheduling them.
- **Scripture retrieval for AI Bible-study products**: when an AI assistant
  answers a Bible question, it quotes real verses fetched from local data,
  verse by verse and checkable at the source — not text generated from memory.

## Two ways to use it

| | Self-hosted (free, open source) | Hosted (zero install) |
|---|---|---|
| Who it's for | Developers who can run Python locally | Products and teams that want to plug in and go |
| How | Clone this repo, `python3 server.py` (see Quick start) | Any MCP client: endpoint `https://church-a.tailc50592.ts.net:8443/mcp` + a key |
| Cost | $0 — data and code fully open | Free trial (100 calls/day); personal tier $15/mo — payment channel being set up, email for a key for now |

The trial key and a client config example are in "Hosted version (zero install)" below and in [HOSTED.md](HOSTED.md).

## What it is

A [Model Context Protocol](https://modelcontextprotocol.io) (MCP) server
that serves the full CUV text — 66 books / 1,189 chapters / 31,103 verses —
locally to MCP clients such as Claude Code, Codex and Cursor: look up
passages, search keywords, get a verse of the day. Run locally, it needs
no network and makes no API calls (the hosted version is reached over the
network — see above).

- **Pure Python standard library**, no external dependencies, Python ≥ 3.9;
- **Data bundled in-repo** (`data/`, ~11 MB) — clone and run;
- stdio transport, hand-written JSON-RPC (initialize / tools/list / tools/call).

## Tools

| Tool | What it does | Main parameters |
|---|---|---|
| `get_passage` | Verses by book/chapter/verse, ranges supported | `book` (3-letter code `JHN` / Chinese 约翰福音 / English `John`), `chapter`, `verse_start`, `verse_end`, `script` (`simplified` default / `traditional`) |
| `search_verses` | Keyword search over both simplified and traditional fields; returns total hit count plus the first N verses | `keyword`, `limit` (default 20, max 100), `testament` (`OT` / `NT`, optional) |
| `verse_of_the_day` | Deterministic verse of the day: `SHA-256(date) mod total verses` — the same date always yields the same verse on any machine | `date` (`YYYY-MM-DD`, default today) |

Examples (verse text verbatim from the dataset):

- `get_passage {book: "John", chapter: 1, verse_start: 1, verse_end: 3}`
- `search_verses {keyword: "神爱世人"}` → exactly 1 hit: John 3:16
- `verse_of_the_day {date: "2026-11-30"}` → 1 Chronicles 21:28

## Quick start

```bash
git clone https://github.com/Ezra-Zhao/bible-cuv-mcp.git
cd bible-cuv-mcp
python3 server.py        # waits for an MCP client on stdio
python3 test_mcp.py      # built-in test: real JSON-RPC calls, 21 assertions
```

## Client configuration

Replace the path with your actual clone path.

**Claude Code**

```bash
claude mcp add bible-cuv -- python3 /path/to/bible-cuv-mcp/server.py
```

or in `.mcp.json` / `~/.claude.json`:

```json
{
  "mcpServers": {
    "bible-cuv": {
      "command": "python3",
      "args": ["/path/to/bible-cuv-mcp/server.py"]
    }
  }
}
```

**Codex** (`~/.codex/config.toml`)

```toml
[mcp_servers.bible-cuv]
command = "python3"
args = ["/path/to/bible-cuv-mcp/server.py"]
```

**Cursor** (`.cursor/mcp.json`, same JSON shape as above)

## Data and licenses

- **Data**: from [bible-cuv-dataset](https://github.com/Ezra-Zhao/bible-cuv-dataset)
  v1.0.0, bundled verbatim; **CC BY 4.0** (attribute the dataset repo),
  see [DATA-LICENSE.md](DATA-LICENSE.md).
- **Code**: MIT © 2026 Guangyi Zhao, see [LICENSE](LICENSE).
- The 1919 translation itself is in the public domain; see the base-text
  note at the top for this repo's labeling.

## Hosted version (zero install)

Prefer not to install Python locally? Use the hosted endpoint — any MCP client just needs the URL:

- Endpoint: `https://church-a.tailc50592.ts.net:8443/mcp`
- Auth: header `Authorization: Bearer <key>`
- Free trial key (100 calls/day, shared pool): `bk-free-e318ed2db74f16f78bab5543b4685026`
- Personal tier $15/mo (higher limits + priority support): payment channel is being set up — email ezra777.zhao@gmail.com for a key.

Client config example: see [HOSTED.md](HOSTED.md).
