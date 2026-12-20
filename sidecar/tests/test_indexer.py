from pathlib import Path

import pytest

from cockpit.index.embedder import HashEmbedder
from cockpit.index.indexer import Indexer
from cockpit.index.schema import Meta
from cockpit.index.store import IndexStore, index_dir
from vault_fixtures import make_item, make_items


@pytest.fixture
def indexer(tmp_path: Path) -> Indexer:
    store = IndexStore(index_dir(tmp_path / "data", tmp_path / "vault"), Meta(model="m", dim=16))
    return Indexer(store, HashEmbedder(16))


def chunk_ids(indexer: Indexer, doc_id: str) -> list[str]:
    rows = indexer.store.table("chunks").search().where(f"doc_id = '{doc_id}'").to_list()
    return sorted(row["chunk_id"] for row in rows)


def test_reindex_all_reports_progress(indexer: Indexer) -> None:
    events = []
    indexer.reindex_all(make_items(), lambda *args: events.append(args))
    assert events == [(1, 3), (2, 3), (3, 3)]
    assert indexer.store.table("documents").count_rows() == 3


def test_unchanged_sha_is_skipped(indexer: Indexer) -> None:
    record, make_chunks = make_items()[0]
    assert indexer.index_document(record, make_chunks)
    assert not indexer.index_document(record, lambda: pytest.fail("chunked again"))


def test_changed_document_replaces_old_chunks(indexer: Indexer) -> None:
    long = ["# A", *[f"Akapit numer {n} " + "x" * 400 for n in range(4)]]
    record, make_chunks = make_item("Fizyka", "Dluga", long)
    indexer.index_document(record, make_chunks)
    short_record, short_chunks = make_item("Fizyka", "Dluga", ["# A", "Krotko."])
    indexer.index_document(short_record.model_copy(update={"sha256": "new"}), short_chunks)
    assert chunk_ids(indexer, record.doc_id) == [f"{record.doc_id}:0"]
    assert indexer.store.table("documents").count_rows() == 1


def test_remove_document(indexer: Indexer) -> None:
    indexer.reindex_all(make_items())
    first = make_items()[0][0]
    indexer.remove_document(first.doc_id)
    assert indexer.store.table("documents").count_rows() == 2
    assert chunk_ids(indexer, first.doc_id) == []
