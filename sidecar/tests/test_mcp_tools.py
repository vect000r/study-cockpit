import asyncio
import hashlib
import json
from pathlib import Path

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from cockpit.index.embedder import HashEmbedder
from cockpit.index.indexer import Indexer
from cockpit.index.schema import Meta
from cockpit.index.store import IndexStore, index_dir
from cockpit.mcp.server import build_server
from cockpit.mcp.tools import MAX_QUERY_CHARS, CockpitTools, ToolFailure
from vault_fixtures import DOCUMENTS, make_item

COURSES = set(DOCUMENTS)
LONG_DOCUMENT = ("Wstep", ["# Rozdzial", *[f"Akapit numer {n} o entropii." for n in range(8)]])


def snapshot(directory: Path) -> dict[str, str]:
    return {
        str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def directory(tmp_path: Path) -> Path:
    target = index_dir(tmp_path / "data", tmp_path / "vault")
    store = IndexStore(target, Meta(model="m", dim=64))
    items = [make_item(course, title, texts) for course, (title, texts) in DOCUMENTS.items()]
    items.append(make_item("Fizyka", *LONG_DOCUMENT, target=40))
    Indexer(store, HashEmbedder(64)).reindex_all(items)
    return target


def open_tools(directory: Path, scope: list[str] | None = None) -> CockpitTools:
    store = IndexStore(directory, Meta(model="m", dim=64), writable=False)
    return CockpitTools(store, lambda: HashEmbedder(64), lambda: set(COURSES), scope)


def code_of(call) -> str:
    with pytest.raises(ToolFailure) as caught:
        call()
    return caught.value.code


def test_list_scopes_counts_documents(directory: Path) -> None:
    counts = {row["course"]: row["documents"] for row in open_tools(directory).list_scopes()}
    assert counts == {"Fizyka": 2, "Chemia": 1, "Biologia": 1}


def test_search_returns_citable_fields(directory: Path) -> None:
    hit = open_tools(directory).search("mitochondria")[0]
    assert set(hit) == {"chunk_id", "title", "course", "page", "heading_path", "text"}
    assert hit["course"] == "Biologia" and hit["page"] == 1 and "Mitochondria" in hit["text"]


def test_default_scope_can_be_narrowed_but_not_widened(directory: Path) -> None:
    tools = open_tools(directory, ["Chemia", "Biologia"])
    assert {row["course"] for row in tools.list_scopes()} == {"Chemia", "Biologia"}
    assert {hit["course"] for hit in tools.search("energii kwas komorce")} <= {"Chemia", "Biologia"}
    assert {hit["course"] for hit in tools.search("kwas", ["Chemia"])} == {"Chemia"}
    assert code_of(lambda: tools.search("kwas", ["Fizyka"])) == "bad_scope"
    assert code_of(lambda: tools.search("kwas", ["Nieznany"])) == "bad_scope"


def test_caps_on_k_and_query_length(directory: Path) -> None:
    tools = open_tools(directory)
    assert len(tools.search("entropii", k=500)) <= 20
    assert len(tools.search("entropii", k=0)) == 1
    assert tools.search("entropii " + "x" * 5000)
    assert code_of(lambda: tools.search("   ")) == "empty_query"
    assert MAX_QUERY_CHARS == 500


def test_get_passage_with_neighbours(directory: Path) -> None:
    tools = open_tools(directory)
    chunks = tools.store.table("chunks").search().where("doc_id = 'Fizyka-Wstep'").to_list()
    ordered = sorted(chunks, key=lambda row: row["ord"])
    middle = ordered[len(ordered) // 2]
    alone = tools.get_passage(middle["chunk_id"])
    assert alone["text"] == middle["text"] and alone["neighbours"] == []
    near = tools.get_passage(middle["chunk_id"], context=1)
    assert [n["chunk_id"] for n in near["neighbours"]] == [
        ordered[len(ordered) // 2 - 1]["chunk_id"],
        ordered[len(ordered) // 2 + 1]["chunk_id"],
    ]
    assert len(tools.get_passage(middle["chunk_id"], context=9)["neighbours"]) <= 4


def test_unknown_and_out_of_scope_chunks_are_not_found(directory: Path) -> None:
    tools = open_tools(directory)
    assert code_of(lambda: tools.get_passage("missing")) == "not_found"
    chunk_id = tools.search("mitochondria")[0]["chunk_id"]
    scoped = open_tools(directory, ["Chemia"])
    assert code_of(lambda: scoped.get_passage(chunk_id)) == "not_found"
    assert code_of(lambda: scoped.verify_quote(chunk_id, "Mitochondria")) == "not_found"


def test_verify_quote_uses_the_citation_verifier(directory: Path) -> None:
    tools = open_tools(directory)
    hit = tools.search("mitochondria")[0]
    assert tools.verify_quote(hit["chunk_id"], "Mitochondria   wytwarzają\nATP")["ok"]
    assert not tools.verify_quote(hit["chunk_id"], "mitochondria wytwarzają ATP")["ok"]
    assert tools.verify_quote(hit["chunk_id"], "Mitochondria wytwarzają") == {
        "ok": False,
        "reason": "quote_too_short",
    }
    assert tools.verify_quote(hit["chunk_id"], "  ") == {"ok": False, "reason": "empty_quote"}


def test_embedder_loads_lazily_on_first_search(directory: Path) -> None:
    loaded: list[int] = []
    store = IndexStore(directory, Meta(model="m", dim=64), writable=False)
    tools = CockpitTools(
        store, lambda: loaded.append(1) or HashEmbedder(64), lambda: set(COURSES), None
    )
    tools.list_scopes()
    assert loaded == []
    tools.search("entropia")
    tools.search("entropia")
    assert loaded == [1]


def test_client_session_lists_tools_and_searches_without_touching_the_index(
    directory: Path,
) -> None:
    before = snapshot(directory)
    server = build_server(open_tools(directory))

    async def session() -> tuple[list[str], list[dict], bool, str]:
        async with create_connected_server_and_client_session(server) as client:
            names = sorted(tool.name for tool in (await client.list_tools()).tools)
            found = await client.call_tool("search", {"query": "mitochondria", "k": 3})
            payload = json.loads(found.content[0].text)
            failed = await client.call_tool("get_passage", {"chunk_id": "missing"})
            return names, [payload], failed.isError, failed.content[0].text

    names, payloads, failed, message = asyncio.run(session())
    assert names == ["get_passage", "list_scopes", "search", "verify_quote"]
    assert payloads[0]["course"] == "Biologia"
    assert failed and "not_found" in message
    assert snapshot(directory) == before


def test_verify_quote_accepts_hyphenated_line_break_and_ligature(directory: Path) -> None:
    tools = open_tools(directory)
    hit = tools.search("mitochondria")[0]
    assert tools.verify_quote(hit["chunk_id"], "Mitochon-\ndria wytwarzają ATP")["ok"]
