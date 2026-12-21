# Architecture

```mermaid
flowchart LR
  UI[React UI in Tauri window] -->|HTTP with bearer token| API[Python sidecar: FastAPI on 127.0.0.1]
  Rust[Rust shell] -->|launches, reads port and token| API
  Rust --> UI
  API --> Vault[(Obsidian vault)]
  API --> Index[(LanceDB index in app data)]
  API -->|spawns| Claude[your claude CLI]
  Claude -->|stdio MCP, read-only| MCP[cockpit-mcp]
  MCP --> Index
  API --> Anki[AnkiConnect 127.0.0.1:8765]
  API --> Google[Google Calendar API]
  API -->|via gh| GitHub[GitHub]
```

## Layout

```
apps/desktop/        Tauri 2, React 19, Vite, TypeScript
  src/               pages, components, typed API client
  src-tauri/         window, sidecar launch, first-run setup, dialogs
sidecar/             Python 3.12, uv, package cockpit
  src/cockpit/       config, vault, ingest, index, citations, llm, mcp,
                     api, flashcards, anki, integrations
docs/                this documentation
```

## Parts

- The Rust shell starts the sidecar, reads one JSON line with the port and token from its output, and hands them to the UI. It stops the sidecar by closing its input. In development it runs `uv run cockpit serve`; in a release build it runs the virtual environment's Python from the app data folder.
- The sidecar owns all data work: import, indexing, search, citation checks, cards and integrations. One index covers the whole vault; a course is a scope inside it.
- `claude` runs with a locked-down setup: an empty working folder, only the cockpit MCP tools, no built-in tools, and no settings from the project.
- `cockpit-mcp` is a separate read-only process over stdio. See [mcp.md](mcp.md).

## Sidecar API security

- The sidecar listens only on `127.0.0.1` on a random port.
- Every request except `GET /health` needs `Authorization: Bearer <token>`. The token is random per run and compared in constant time.
- A Host check accepts only `127.0.0.1:<port>` and `localhost:<port>`, which blocks DNS rebinding.
- Cross-origin access is allowed only for the app's own origins.
