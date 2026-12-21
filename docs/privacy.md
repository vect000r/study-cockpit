# Privacy

Study Cockpit runs on your computer. Your vault, the search index and your chats are not uploaded to any server run by this project, and the project has no server.

## What stays local

- Your documents, notes, chats and cards live in your vault.
- The search index lives in the app data folder, never inside the vault.
- The app talks to its Python sidecar only on `127.0.0.1`, with a random token per run.

## Network calls

| Call | When | Who makes it |
| --- | --- | --- |
| Model downloads from Hugging Face (embedding model and Docling models) | the first time you import a file | the sidecar |
| `uv` downloads Python packages | first-run setup | `uv` |
| Questions and card generation | each time you ask | your own `claude`, which sends the retrieved passages and your question to Anthropic under your own account |
| Google OAuth and Calendar API | only after you connect Google | the sidecar, to `accounts.google.com`, `oauth2.googleapis.com` and `www.googleapis.com` |
| GitHub API | only when you use Repos | your own `gh` |
| AnkiConnect | only when you sync | the sidecar, to `127.0.0.1:8765` on your machine |

There is no analytics, no telemetry and no auto-updater.

## Secrets

- The app never handles your Claude or GitHub tokens. `claude` and `gh` keep their own sign-ins.
- Your Google client id, client secret and refresh token are stored in the OS keychain (Secret Service on Linux, Credential Manager on Windows). They are not written to files or logs.
- The optional API key is stored in the same keychain and is passed only to the `claude` child process.

## Calendar data

- The app writes only to its own "Study" calendar.
- It reads only the calendars you tick.
- Events from your other calendars are never saved to the vault and never sent to Claude.
