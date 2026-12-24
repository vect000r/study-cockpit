from pathlib import Path

import yaml
from pydantic import ValidationError

from cockpit.citations.normalise import normalise
from cockpit.eval.models import Expected, GoldenItem, GoldenSet
from cockpit.ingest.provenance import body_of, read_provenance
from cockpit.vault.courses import read_front_matter


class GoldenError(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


class DocText:
    def __init__(self, markdown_path: Path, vault: Path) -> None:
        fields = read_front_matter(markdown_path)
        pages = fields.get("pages")
        self.pages = int(pages) if isinstance(pages, str) and pages.isdigit() else 0
        text = markdown_path.read_text(encoding="utf-8")
        body = body_of(text)
        self.folded, self.offsets = normalise(body)
        provenance = vault / ".cockpit" / "provenance" / f"{fields.get('doc_id')}.json"
        self.blocks = read_provenance(provenance)

    def pages_of(self, quote: str) -> set[int] | None:
        needle = normalise(quote)[0]
        found = set()
        start = self.folded.find(needle)
        while start != -1 and needle:
            offset = self.offsets[start]
            found.update(
                block.page
                for block in self.blocks
                if block.page is not None and block.md_start <= offset < block.md_end
            )
            start = self.folded.find(needle, start + 1)
        return found or None


def load_docs(vault: Path, course: str) -> dict[str, DocText]:
    sources = vault / "Courses" / course / "Sources"
    return {path.stem: DocText(path, vault) for path in sorted(sources.glob("*.md"))}


def check_item(item: GoldenItem, course: str, docs: dict[str, DocText]) -> list[str]:
    problems: list[str] = []

    def fail(message: str) -> None:
        problems.append(f"{item.id}: {message}")

    if item.scope not in (course, "all"):
        fail(f"scope {item.scope!r} is neither the course nor 'all'")
    known: list[Expected] = []
    for target in item.expected:
        doc = docs.get(target.doc)
        if doc is None:
            fail(f"doc {target.doc!r} is not in the vault")
            continue
        bad = [page for page in target.pages if not 1 <= page <= doc.pages]
        if bad:
            fail(f"pages {bad} are outside 1..{doc.pages} of {target.doc!r}")
            continue
        known.append(target)
    for quote in item.key_quotes:
        if not any(location_matches(quote, target, docs) for target in known):
            fail(f"quote {quote!r} is not on an expected page")
    return problems


def location_matches(quote: str, target: Expected, docs: dict[str, DocText]) -> bool:
    pages = docs[target.doc].pages_of(quote)
    return pages is not None and bool(pages & set(target.pages))


def validate(golden: GoldenSet, vault: Path) -> list[str]:
    docs = load_docs(vault, golden.course)
    problems: list[str] = []
    seen: set[str] = set()
    for item in golden.items:
        if item.id in seen:
            problems.append(f"{item.id}: duplicate id")
        seen.add(item.id)
        problems.extend(check_item(item, golden.course, docs))
    return problems


def describe(raw: object, issue: dict) -> str:
    where = ".".join(str(part) for part in issue["loc"])
    loc = issue["loc"]
    if len(loc) > 1 and loc[0] == "items" and isinstance(loc[1], int) and isinstance(raw, dict):
        items = raw.get("items", [])
        if loc[1] < len(items) and isinstance(items[loc[1]], dict):
            return f"{items[loc[1]].get('id', loc[1])}: {where}: {issue['msg']}"
    return f"{where}: {issue['msg']}"


def load_golden(path: str | Path) -> GoldenSet:
    file = Path(path)
    raw = yaml.safe_load(file.read_text(encoding="utf-8"))
    try:
        golden = GoldenSet.model_validate(raw)
    except ValidationError as error:
        raise GoldenError([describe(raw, issue) for issue in error.errors()]) from None
    problems = validate(golden, (file.parent / golden.vault).resolve())
    if problems:
        raise GoldenError(problems)
    return golden
