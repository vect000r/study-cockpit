# Quick start

You need about 20 minutes and a folder to use as your vault, for example an existing Obsidian vault.

## 1. Install the tools

| Tool | Needed | Linux | Windows |
| --- | --- | --- | --- |
| uv | yes | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | `winget install --id=astral-sh.uv -e` |
| Claude Code | yes | `curl -fsSL https://claude.ai/install.sh \| bash` | `irm https://claude.ai/install.ps1 \| iex` in PowerShell |
| Anki with the AnkiConnect add-on | optional | install Anki, then add-on code `2055492159` | the same |
| GitHub CLI `gh` | optional | install from https://cli.github.com | `winget install --id GitHub.cli -e` |

Notes:

- Run `claude` once in a terminal and sign in. On Windows use the native installer above so that `claude.exe` exists; the app looks for it on `PATH`.
- Run `gh auth login` if you want the Repos page.
- On Linux, Google sign-in and the optional API key are stored in the Secret Service keyring, so GNOME Keyring or KWallet must be running.

## 2. Install the app

Download the installer from the releases page of the repository.

- Linux: install the `.deb`, or make the `.AppImage` executable and run it.
- Windows: run the `.exe`. The installer is unsigned, so SmartScreen warns you. Choose **More info**, then **Run anyway**. It installs for the current user only.

On the first start the app checks for `uv`. If it is missing, the first-run screen shows the install command for your system and a **Check again** button. Then **Install tools** downloads the Python environment once; progress is shown on screen. Models for reading PDFs and searching download the first time you import a file.

## 3. Pick a vault and ask a question

1. Open **Settings** and choose your vault folder with **Choose folder**. The setup list shows what is ready: vault, `claude`, Anki and `gh`.
2. Create a course with **New course** in the header.
3. Drop a PDF on the import area of **Home**. When the job finishes, the source appears under Sources.
4. Open **Chat**, keep the course scope, and ask a question about the PDF.
5. Click a citation chip to open the page with the quote highlighted.

If nothing in your sources supports an answer, the app says "Not found in your sources" instead of guessing.

## Next steps

- [Flashcards and Anki](flashcards.md)
- [Google Calendar deadlines and GitHub repos](integrations.md)
- [MCP server for Claude Code](mcp.md)

## Using your own Claude plan or an API key

The app runs your own signed-in `claude`, so questions count against your own plan limits. If the limit is reached you can switch to the optional API key mode in Settings; that mode bills your key. Anthropic's terms for this use were last re-checked on 2026-12-16; check them again before relying on it.
