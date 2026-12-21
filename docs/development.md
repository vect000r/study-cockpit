# Development

## Run the parts

```
cd sidecar
uv sync
uv run cockpit serve
```

`serve` prints a JSON line with `port` and `token`; send the token as a bearer header. Other commands: `uv run cockpit bootstrap`, `uv run cockpit-mcp --vault <path>`.

```
cd apps/desktop
npm ci
npm run dev
npm run tauri dev
```

`npm run dev` serves the UI only. `npm run tauri dev` builds the Rust shell and starts the sidecar with `uv run`. On Linux the Tauri build needs `libwebkit2gtk-4.1-dev`, `libappindicator3-dev`, `librsvg2-dev`, `patchelf`, `libxdo-dev` and `libssl-dev`.

## Tests and checks

| Part | Commands |
| --- | --- |
| sidecar, in `sidecar/` | `uv run ruff check`, `uv run ruff format --check`, `uv run pytest -m "not docling and not slow"` |
| web, in `apps/desktop/` | `npm run lint`, `npx tsc --noEmit`, `npm test` |
| Rust, in `apps/desktop/src-tauri/` | `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`, `cargo test` |

Markers: `docling` needs the Docling models and `slow` may download models. CI runs them in a separate job when ingest or index code changes: `uv run pytest -m "docling or slow"`.

## Release

Pushing a tag `v*` runs `release.yml`, which builds a draft release with a `.deb`, an AppImage and a Windows installer, all unsigned. Running the workflow by hand with `dry_run` builds the installers as artifacts without a release.

## Rules

- No comments of any kind in code or config: no `#`, `//`, `/* */`, docstrings or commented-out code. Use clear names. Markdown docs are fine.
- Every behaviour change has tests. Course names, dates and paths come from config or the vault, never from code.
- Secrets, tokens and document text never appear in logs, files or commits.
- The product name never contains "Claude Code" or "Anthropic".

## Pull requests

- One package is one branch `pkg/PKG-XX-slug` and one pull request. Work lands on an epic branch `epic/<n>-<name>`; only the repository owner merges an epic into `main`.
- At most 400 changed lines per pull request. Lockfiles, Tauri generated files and icons, and binary fixtures do not count.
- The body is exactly two sentences: what changed and how to check it.
- Every commit ends with the two co-author trailers. No force pushes, and nothing goes straight to `main`.
- A reviewer posts `APPROVE` or `CHANGES REQUESTED`. After approval and green CI the author squash-merges into the epic.
