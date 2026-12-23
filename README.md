<div align="center">

# Study Cockpit

**A local-first study workspace for your Obsidian vault.**
Import course material, ask questions with verified citations, make flashcards, and keep deadlines next to your notes.

[![CI](https://github.com/vect000r/study-cockpit/actions/workflows/ci.yml/badge.svg)](https://github.com/vect000r/study-cockpit/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/vect000r/study-cockpit?include_prereleases&sort=semver)](https://github.com/vect000r/study-cockpit/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Platforms](https://img.shields.io/badge/platform-Linux%20%7C%20Windows-lightgrey)

[Quick start](docs/quick-start.md) ·
[Documentation](#documentation) ·
[Architecture](docs/architecture.md) ·
[Contributing](CONTRIBUTING.md)

</div>

---

Study Cockpit is an open-source alternative to cloud notebook tools. Your documents stay in a folder you own, the search index lives on your machine, and answers come from the Claude Code you install and sign in to yourself. Every claim in an answer is backed by a quote that is checked against your sources; claims that cannot be backed are removed.

<!-- Screenshot: docs/images/home.png -->

## Features

| | |
| --- | --- |
| **Import anything** | PDF, DOCX, PPTX, HTML and Markdown go into a course folder of your vault, with page and position data kept for every passage. |
| **Grounded answers** | Ask about one course or the whole vault. Each claim carries a verified quote, and the app says "Not found in your sources" instead of guessing. |
| **Click-through citations** | A citation opens the source at the right page with the quote highlighted. |
| **Flashcards** | Generate cards from a chat or a passage, review them, store them in your vault and sync them to Anki. |
| **Deadlines** | An app-owned "Study" Google calendar plus any calendars you pick. |
| **Repos** | Status of the GitHub repositories you link to a course. |
| **MCP server** | A read-only MCP server lets Claude Code search your vault outside the app. |
| **Course home** | Sources, chats, cards, deadlines and repos for a course on one page. |

## Why local-first

- **Your files stay yours.** Sources and notes are plain files in your vault; the index is stored in the app data folder.
- **No account with us.** There is no Study Cockpit server. The app talks to your own `claude`, and optionally to Google, GitHub and AnkiConnect when you connect them.
- **Locked down by default.** The background service listens on `127.0.0.1` only and requires a per-session token. Secrets are kept in the system keyring.

See [docs/privacy.md](docs/privacy.md) for exactly what leaves your machine.

## Installation

Download the latest installer from the [releases page](https://github.com/vect000r/study-cockpit/releases).

| Platform | Package |
| --- | --- |
| Linux | `.deb` or `.AppImage` |
| Windows | `.exe` installer (unsigned; choose **More info**, then **Run anyway**) |

**Requirements**

- [uv](https://docs.astral.sh/uv/) for the Python environment, installed on first run
- [Claude Code](https://claude.ai/code), signed in
- Optional: Anki with AnkiConnect, GitHub CLI `gh`, a Google account

The full walkthrough takes about 20 minutes: [docs/quick-start.md](docs/quick-start.md).

## How it works

```mermaid
flowchart LR
  UI[React UI in Tauri] -->|HTTP + token| API[Python sidecar on 127.0.0.1]
  API --> Vault[(Obsidian vault)]
  API --> Index[(LanceDB index)]
  API -->|spawns| Claude[your claude CLI]
  Claude -->|read-only MCP| Index
```

A Tauri 2 shell (Rust) hosts a React 19 UI and launches a Python 3.12 FastAPI sidecar that handles import, indexing, search, citation checking and integrations. Details in [docs/architecture.md](docs/architecture.md).

## Development

```sh
# sidecar
cd sidecar && uv sync && uv run cockpit serve

# desktop app
cd apps/desktop && npm ci && npm run tauri dev
```

| Part | Checks |
| --- | --- |
| Sidecar | `uv run ruff check`, `uv run pytest -m "not slow"` |
| Web UI | `npm run lint`, `npm test` |
| Rust | `cargo clippy --all-targets -- -D warnings`, `cargo test` |

Linux build dependencies, test markers and the release process are in [docs/development.md](docs/development.md).

## Documentation

- [Quick start](docs/quick-start.md)
- [Privacy](docs/privacy.md)
- [Citations](docs/citations.md)
- [Flashcards and Anki](docs/flashcards.md)
- [Integrations](docs/integrations.md)
- [MCP server](docs/mcp.md)
- [Architecture](docs/architecture.md)
- [Development](docs/development.md)

## Contributing

Issues and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first; every behaviour change needs tests.

## License

Released under the [MIT License](LICENSE). Dependency licences are audited in [docs/licences.md](docs/licences.md).

Study Cockpit is not affiliated with Anthropic, Google, Obsidian or Anki. Those names belong to their owners and are used only to describe what the app works with.
