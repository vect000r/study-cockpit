# Contributing

- One package is one branch `pkg/PKG-XX-slug` and one pull request against `main`. No stacked pull requests.
- Only the repository owner merges into `main`. Reviewers post a verdict, builders never merge.
- At most 400 changed lines per pull request. Lockfiles, Tauri generated files (`src-tauri/gen/`, icons) and binary test fixtures do not count.
- No comments of any kind in code: Python, TypeScript, Rust, CSS, YAML, TOML and shell, including docstrings and `///`. Use clear names instead.
- The pull request body is exactly two sentences.
- Every commit ends with both co-author trailers, one for the owner and one for OpenBot.
- No force pushes, and nothing is pushed straight to `main`.
- Every behaviour change comes with tests. Course names, dates and paths are never hard-coded; they come from config or the vault.
- Secrets, tokens and document text never appear in logs, files or commits.
- The product name never contains "Claude Code" or "Anthropic".
