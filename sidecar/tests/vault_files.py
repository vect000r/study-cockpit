import hashlib
import json
from pathlib import Path

from cockpit.ingest.models import RawBlock
from cockpit.ingest.provenance import assemble, write_provenance
from vault_fixtures import DOCUMENTS


def add_source(vault: Path, course: str, title: str, texts: list[str]) -> str:
    body, blocks = assemble([RawBlock(text=text, kind="text", page=1) for text in texts])
    doc_id = hashlib.sha256(body.encode("utf-8")).hexdigest()
    sources = vault / "Courses" / course / "Sources"
    sources.mkdir(parents=True, exist_ok=True)
    header = f"---\ndoc_id: {doc_id}\ntitle: {json.dumps(title, ensure_ascii=False)}\n---\n\n"
    (sources / f"{title}.md").write_text(header + body, encoding="utf-8")
    write_provenance(vault / ".cockpit" / "provenance" / f"{doc_id}.json", blocks)
    return doc_id


def make_vault(root: Path) -> Path:
    vault = root / "vault"
    for course, (title, texts) in DOCUMENTS.items():
        add_source(vault, course, title, texts)
    return vault
