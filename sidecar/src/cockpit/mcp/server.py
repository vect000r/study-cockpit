import argparse
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from cockpit.config.store import ConfigStore
from cockpit.index.embedder import OnnxEmbedder
from cockpit.index.schema import Meta
from cockpit.index.store import IndexStore, index_dir
from cockpit.mcp.tools import CockpitTools
from cockpit.settings import Settings
from cockpit.vault.courses import list_courses

CITATION = 'Cite as [[cite:<chunk_id>|"<exact quote>"]] with a quote copied verbatim from the text.'


def build_server(tools: CockpitTools) -> FastMCP:
    server = FastMCP("cockpit")

    @server.tool(description="List the courses in the vault with their document counts.")
    def list_scopes() -> list[dict[str, Any]]:
        return tools.list_scopes()

    @server.tool(
        description=(
            "Search the course materials. Returns chunk_id, title, course, page, heading_path "
            "and text for each hit. scope may only narrow the default scope. " + CITATION
        )
    )
    def search(query: str, scope: list[str] | None = None, k: int = 8) -> list[dict[str, Any]]:
        return tools.search(query, scope, k)

    @server.tool(
        description=(
            "Fetch one chunk by chunk_id, with up to `context` neighbouring chunks on each "
            "side (at most 2). " + CITATION
        )
    )
    def get_passage(chunk_id: str, context: int = 0) -> dict[str, Any]:
        return tools.get_passage(chunk_id, context)

    @server.tool(
        description=(
            "Check that a quote appears verbatim in a chunk, ignoring whitespace. "
            "Returns {ok, reason}. " + CITATION
        )
    )
    def verify_quote(chunk_id: str, quote: str) -> dict[str, Any]:
        return tools.verify_quote(chunk_id, quote)

    return server


def build_tools(vault: Path | None, scope: list[str] | None, settings: Settings) -> CockpitTools:
    configs = ConfigStore(settings.data_dir)
    config = configs.load()
    chosen = vault or config.vault_path or settings.vault_path
    if chosen is None:
        raise SystemExit("Vault is not configured: pass --vault <path>")
    chosen = chosen.resolve()
    store = IndexStore(
        index_dir(settings.data_dir, chosen),
        Meta(model=config.embedding_model, dim=settings.embedding_dim),
        writable=False,
    )

    def embedder():
        return OnnxEmbedder(
            config.embedding_model,
            settings.embedding_dim,
            settings.embedding_batch_size,
            settings.data_dir / "models",
        )

    def known() -> set[str]:
        return {course.name for course in list_courses(chosen, config.courses_dir)}

    return CockpitTools(store, embedder, known, scope)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="cockpit-mcp")
    parser.add_argument("--vault", type=Path)
    parser.add_argument("--scope", action="append")
    arguments = parser.parse_args(argv)
    tools = build_tools(arguments.vault, arguments.scope, Settings())
    build_server(tools).run(transport="stdio")
