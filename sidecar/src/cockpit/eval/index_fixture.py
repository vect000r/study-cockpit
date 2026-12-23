import shutil
import tempfile
import weakref
from pathlib import Path

from cockpit.index.embedder import DEFAULT_MODEL, Embedder, HashEmbedder, OnnxEmbedder
from cockpit.index.indexer import Indexer
from cockpit.index.schema import Meta
from cockpit.index.sources import source_items
from cockpit.index.store import IndexStore
from cockpit.settings import Settings

COURSES_DIR = "Courses"


def build(
    vault: Path,
    embedder: Embedder,
    model: str = "eval",
    settings: Settings | None = None,
) -> IndexStore:
    directory = Path(tempfile.mkdtemp(prefix="cockpit-eval-index-"))
    store = IndexStore(directory, Meta(model=model, dim=embedder.dim))
    weakref.finalize(store, shutil.rmtree, directory, True)
    items = source_items(vault, COURSES_DIR, settings or Settings(data_dir=directory))
    Indexer(store, embedder).reindex_all(items)
    return store


def make_embedder(
    kind: str, model: str = DEFAULT_MODEL, settings: Settings | None = None
) -> Embedder:
    chosen = settings or Settings()
    if kind == "hash":
        return HashEmbedder(chosen.embedding_dim)
    if kind == "onnx":
        return OnnxEmbedder(
            model,
            chosen.embedding_dim,
            chosen.embedding_batch_size,
            chosen.data_dir / "models",
        )
    raise ValueError(f"Unknown embedder: {kind}")
