from pathlib import Path

from cockpit.index.embedder import HashEmbedder
from cockpit.index.indexer import Indexer
from cockpit.index.schema import Meta
from cockpit.index.store import IndexStore, index_dir
from vault_fixtures import make_items


def test_schema_creation_and_location(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    directory = index_dir(tmp_path / "data", vault)
    store = IndexStore(directory, Meta(model="m", dim=16))
    assert vault not in directory.parents
    assert store.table("documents").count_rows() == 0
    assert store.table("chunks").schema.field("vector").type.list_size == 16
    assert (directory / "meta.json").is_file()
    assert not store.stale


def test_model_change_marks_stale_and_rebuilds(tmp_path: Path) -> None:
    directory = index_dir(tmp_path / "data", tmp_path / "vault")
    indexer = Indexer(IndexStore(directory, Meta(model="a", dim=16)), HashEmbedder(16))
    indexer.reindex_all(make_items())
    assert indexer.store.table("chunks").count_rows() > 0
    changed = IndexStore(directory, Meta(model="b", dim=8))
    assert changed.stale
    assert changed.table("chunks").count_rows() == 0
    assert changed.table("chunks").schema.field("vector").type.list_size == 8


def test_read_only_connection_sees_written_data(tmp_path: Path) -> None:
    directory = index_dir(tmp_path / "data", tmp_path / "vault")
    meta = Meta(model="m", dim=16)
    writer = Indexer(IndexStore(directory, meta), HashEmbedder(16))
    reader = IndexStore(directory, meta, writable=False)
    writer.reindex_all(make_items())
    assert reader.table("documents").count_rows() == 3
