import hashlib
from pathlib import Path

import lancedb
from lancedb.index import FTS

from cockpit.index.schema import Meta, chunks_schema, documents_schema

FTS_CONFIG = FTS(stem=False, remove_stop_words=False, lower_case=True, ascii_folding=True)


def index_dir(data_dir: Path, vault: Path) -> Path:
    return data_dir / "index" / hashlib.sha256(str(vault).encode("utf-8")).hexdigest()[:16]


class IndexStore:
    def __init__(self, directory: Path, meta: Meta, writable: bool = True) -> None:
        self.directory = directory
        self.meta = meta
        self.stale = False
        if writable:
            directory.mkdir(parents=True, exist_ok=True)
        self.db = lancedb.connect(str(directory))
        if writable:
            self.prepare()

    @property
    def meta_path(self) -> Path:
        return self.directory / "meta.json"

    def stored_meta(self) -> Meta | None:
        if not self.meta_path.is_file():
            return None
        return Meta.model_validate_json(self.meta_path.read_text(encoding="utf-8"))

    def prepare(self) -> None:
        stored = self.stored_meta()
        if stored == self.meta and "chunks" in self.names():
            return
        changed = stored is not None and stored != self.meta
        self.reset()
        self.stale = changed

    def reset(self) -> None:
        self.db.create_table("documents", schema=documents_schema(), mode="overwrite")
        self.db.create_table("chunks", schema=chunks_schema(self.meta.dim), mode="overwrite")
        self.meta_path.write_text(self.meta.model_dump_json(), encoding="utf-8")

    def names(self) -> list[str]:
        return list(self.db.list_tables())

    def table(self, name: str):
        return self.db.open_table(name) if name in self.names() else None

    def refresh_fts(self) -> None:
        chunks = self.table("chunks")
        if chunks is not None and chunks.count_rows():
            chunks.create_index("text", config=FTS_CONFIG, replace=True)
