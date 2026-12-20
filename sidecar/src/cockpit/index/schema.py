import pyarrow as pa
from pydantic import BaseModel

SCHEMA_VERSION = 1
SOURCE = "source"
NOTE = "note"


class Meta(BaseModel):
    model: str
    dim: int
    schema_version: int = SCHEMA_VERSION


def documents_schema() -> pa.Schema:
    return pa.schema(
        [
            ("doc_id", pa.string()),
            ("course", pa.string()),
            ("path", pa.string()),
            ("kind", pa.string()),
            ("sha256", pa.string()),
            ("title", pa.string()),
            ("indexed_at", pa.string()),
        ]
    )


def chunks_schema(dim: int) -> pa.Schema:
    return pa.schema(
        [
            ("chunk_id", pa.string()),
            ("doc_id", pa.string()),
            ("course", pa.string()),
            ("ord", pa.int32()),
            ("text", pa.string()),
            ("embed_text", pa.string()),
            ("heading_path", pa.list_(pa.string())),
            ("spans_json", pa.string()),
            ("first_page", pa.int32()),
            ("vector", pa.list_(pa.float32(), dim)),
        ]
    )


def quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"
