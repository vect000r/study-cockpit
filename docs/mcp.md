# cockpit-mcp

A read-only MCP server over stdio. It opens the search index built by the app and never writes to it. Index the vault in the app first.

## Add to Claude Code

```
claude mcp add cockpit -- cockpit-mcp --vault <path>
```

Without `--vault` the server uses the vault from the app config. Repeat `--scope <course>` to limit the default scope; a `search` call may narrow it but never widen it.

## Tools

| Tool | Arguments | Returns |
| --- | --- | --- |
| `list_scopes` | none | courses with document counts |
| `search` | `query` (max 500 chars), `scope` (optional), `k` (default 8, max 20) | chunk_id, title, course, page, heading_path, text |
| `get_passage` | `chunk_id`, `context` (0 to 2 neighbours on each side) | the chunk and its neighbours |
| `verify_quote` | `chunk_id`, `quote` | `{ok, reason}`, whitespace-insensitive exact match |

Errors are short codes: `not_found`, `bad_scope`, `empty_query`.

Cite as `[[cite:<chunk_id>|"<exact quote>"]]`.

## In the installed app

The installer puts the Python environment in the app data folder. Use its `cockpit-mcp` for the command above.

| System | Path |
| --- | --- |
| Linux | `~/.local/share/dev.vect000r.studycockpit/venv/bin/cockpit-mcp` |
| Windows | `%LOCALAPPDATA%\dev.vect000r.studycockpit\venv\Scripts\cockpit-mcp.exe` |

`uv run cockpit bootstrap` in a development checkout prints the same path as JSON.
