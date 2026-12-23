import json
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import BaseModel

from cockpit.eval import metrics
from cockpit.eval.models import GoldenItem, GoldenSet
from cockpit.index.search import search
from cockpit.index.store import IndexStore

DEFAULT_KS = (1, 3, 5, 8)
DOC_PAGE = 0
SCOPE_ALL = "all"


class RankedChunk(BaseModel):
    chunk_id: str
    doc: str
    pages: list[int]

    def page_targets(self) -> set[metrics.Target]:
        return {(self.doc, page) for page in self.pages}

    def doc_targets(self) -> set[metrics.Target]:
        return {(self.doc, DOC_PAGE)}


class Scores(BaseModel):
    recall: dict[int, float]
    hit: dict[int, float]
    mrr: float
    rank: int | None


class ItemScore(BaseModel):
    id: str
    lang: str
    scope: str
    tags: list[str]
    ranked: list[RankedChunk]
    page: Scores
    doc: Scores


class Aggregate(BaseModel):
    count: int
    page: Scores
    doc: Scores


class RetrievalResult(BaseModel):
    embedder: str
    ks: list[int]
    skipped: int
    items: list[ItemScore]
    overall: Aggregate
    by_lang: dict[str, Aggregate]
    by_tag: dict[str, Aggregate]
    by_scope: dict[str, Aggregate]


def chunk_lookup(store: IndexStore) -> dict[str, RankedChunk]:
    documents = {
        row["doc_id"]: Path(row["path"]).stem for row in store.table("documents").search().to_list()
    }
    rows = store.table("chunks").search().select(["chunk_id", "doc_id", "spans_json"]).to_list()
    lookup = {}
    for row in rows:
        spans = json.loads(row["spans_json"])
        pages = sorted({span["page"] for span in spans if span["page"] is not None})
        lookup[row["chunk_id"]] = RankedChunk(
            chunk_id=row["chunk_id"], doc=documents[row["doc_id"]], pages=pages
        )
    return lookup


def score(
    ranked: Sequence[set[metrics.Target]], expected: set[metrics.Target], ks: Sequence[int]
) -> Scores:
    return Scores(
        recall={k: metrics.recall_at_k(ranked, expected, k) for k in ks},
        hit={k: metrics.hit_at_k(ranked, expected, k) for k in ks},
        mrr=metrics.reciprocal_rank(ranked, expected),
        rank=metrics.first_relevant_rank(ranked, expected),
    )


def score_item(item: GoldenItem, ranked: list[RankedChunk], ks: Sequence[int]) -> ItemScore:
    expected = {(target.doc, page) for target in item.expected for page in target.pages}
    expected_docs = {(target.doc, DOC_PAGE) for target in item.expected}
    return ItemScore(
        id=item.id,
        lang=item.lang,
        scope=item.scope,
        tags=item.tags,
        ranked=ranked,
        page=score([chunk.page_targets() for chunk in ranked], expected, ks),
        doc=score([chunk.doc_targets() for chunk in ranked], expected_docs, ks),
    )


def average(scores: Sequence[Scores], ks: Sequence[int]) -> Scores:
    ranks = [value.rank for value in scores if value.rank is not None]
    return Scores(
        recall={k: metrics.mean([value.recall[k] for value in scores]) for k in ks},
        hit={k: metrics.mean([value.hit[k] for value in scores]) for k in ks},
        mrr=metrics.mean([value.mrr for value in scores]),
        rank=round(metrics.mean([float(rank) for rank in ranks])) if ranks else None,
    )


def aggregate(items: Sequence[ItemScore], ks: Sequence[int]) -> Aggregate:
    return Aggregate(
        count=len(items),
        page=average([item.page for item in items], ks),
        doc=average([item.doc for item in items], ks),
    )


def grouped(
    items: Sequence[ItemScore], keys: Callable[[ItemScore], list[str]], ks: Sequence[int]
) -> dict[str, Aggregate]:
    groups: dict[str, list[ItemScore]] = {}
    for item in items:
        for key in keys(item):
            groups.setdefault(key, []).append(item)
    return {key: aggregate(members, ks) for key, members in sorted(groups.items())}


def evaluate_retrieval(
    golden: GoldenSet,
    store: IndexStore,
    embedder,
    ks: Sequence[int] = DEFAULT_KS,
    name: str = "",
) -> RetrievalResult:
    deepest = max(ks)
    lookup = chunk_lookup(store)
    known = {golden.course}
    scored = []
    for item in golden.items:
        if not item.answerable:
            continue
        scope = None if item.scope == SCOPE_ALL else [item.scope]
        hits = search(store, embedder, item.question, scope, known, k=deepest)
        scored.append(score_item(item, [lookup[hit.chunk_id] for hit in hits], ks))
    return RetrievalResult(
        embedder=name,
        ks=list(ks),
        skipped=len(golden.items) - len(scored),
        items=scored,
        overall=aggregate(scored, ks),
        by_lang=grouped(scored, lambda item: [item.lang], ks),
        by_tag=grouped(scored, lambda item: item.tags, ks),
        by_scope=grouped(scored, lambda item: ["all" if item.scope == SCOPE_ALL else "course"], ks),
    )
