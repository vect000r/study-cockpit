from pathlib import Path

import pytest

from cockpit.eval import index_fixture
from cockpit.eval.golden import load_golden
from cockpit.eval.models import GoldenItem, GoldenSet
from cockpit.eval.retrieval import (
    RankedChunk,
    chunk_lookup,
    evaluate_retrieval,
    score_item,
)
from cockpit.index.embedder import HashEmbedder

GOLDEN = Path(__file__).parent.parent / "eval" / "golden" / "demo.yaml"


def vault_of(golden: GoldenSet) -> Path:
    return (GOLDEN.parent / golden.vault).resolve()


@pytest.fixture(scope="module")
def golden() -> GoldenSet:
    return load_golden(GOLDEN)


@pytest.fixture(scope="module")
def indexed(golden):
    embedder = HashEmbedder(64)
    return index_fixture.build(vault_of(golden), embedder), embedder


@pytest.fixture(scope="module")
def result(golden, indexed):
    store, embedder = indexed
    return evaluate_retrieval(golden, store, embedder, name="hash")


def item(expected_pages: list[int]) -> GoldenItem:
    return GoldenItem(
        id="x1",
        question="q",
        lang="en",
        scope="Demo",
        answerable=True,
        expected=[{"doc": "doc", "pages": expected_pages}],
        reference_answer="a",
        key_quotes=["quote"],
        tags=["keyword"],
    )


def test_chunk_spanning_pages_two_and_three_matches_page_three() -> None:
    spanning = RankedChunk(chunk_id="c1", doc="doc", pages=[2, 3])
    other = RankedChunk(chunk_id="c2", doc="doc", pages=[1])
    scored = score_item(item([3]), [other, spanning], (1, 3))
    assert scored.page.rank == 2
    assert scored.page.hit[1] == 0.0
    assert scored.page.hit[3] == 1.0
    assert scored.page.mrr == 0.5


def test_document_level_ignores_the_page() -> None:
    wrong_page = RankedChunk(chunk_id="c1", doc="doc", pages=[1])
    scored = score_item(item([3]), [wrong_page], (1,))
    assert scored.page.hit[1] == 0.0
    assert scored.doc.hit[1] == 1.0


def test_lookup_maps_every_chunk_to_a_document_and_pages(indexed) -> None:
    store, _ = indexed
    lookup = chunk_lookup(store)
    assert lookup
    assert all(chunk.doc and chunk.pages for chunk in lookup.values())
    assert {chunk.doc for chunk in lookup.values()} >= {"probability-intro", "bazy-danych"}


def test_only_answerable_items_are_scored(golden, result) -> None:
    answerable = [entry for entry in golden.items if entry.answerable]
    assert len(result.items) == len(answerable)
    assert result.skipped == len(golden.items) - len(answerable) > 0


def test_keyword_items_meet_the_golden_threshold(golden, result) -> None:
    floor = golden.thresholds["keyword_hit_at_5"]
    assert result.by_tag["keyword"].page.hit[5] >= floor


def test_breakdowns_cover_languages_tags_and_scopes(result) -> None:
    assert set(result.by_lang) == {"pl", "en"}
    assert {"keyword", "paraphrase", "cross_lang", "multi_doc", "table", "ocr"} <= set(
        result.by_tag
    )
    assert set(result.by_scope) <= {"all", "course"}
    assert result.overall.count == sum(group.count for group in result.by_lang.values())


def test_document_level_is_at_least_page_level(result) -> None:
    for k in result.ks:
        assert result.overall.doc.hit[k] >= result.overall.page.hit[k]
        assert result.overall.doc.recall[k] >= result.overall.page.recall[k]


def test_run_is_deterministic(golden, indexed, result) -> None:
    store, embedder = indexed
    again = evaluate_retrieval(golden, store, embedder, name="hash")
    assert again.model_dump() == result.model_dump()


def test_fresh_index_gives_the_same_scores(golden, result) -> None:
    embedder = HashEmbedder(64)
    store = index_fixture.build(vault_of(golden), embedder)
    again = evaluate_retrieval(golden, store, embedder, name="hash")
    assert again.overall == result.overall


def test_unknown_embedder_kind_is_rejected() -> None:
    with pytest.raises(ValueError):
        index_fixture.make_embedder("magic")


def test_hash_embedder_kind_uses_configured_dimension() -> None:
    assert index_fixture.make_embedder("hash").dim == 768


@pytest.mark.slow
def test_onnx_reports_paraphrase_and_cross_language_separately(golden) -> None:
    embedder = index_fixture.make_embedder("onnx")
    store = index_fixture.build(vault_of(golden), embedder, model="onnx")
    outcome = evaluate_retrieval(golden, store, embedder, name="onnx")
    assert {"paraphrase", "cross_lang"} <= set(outcome.by_tag)


def test_ranx_agrees_on_random_runs() -> None:
    ranx = pytest.importorskip("ranx")
    from cockpit.eval import metrics

    ranked = [{("a", 1)}, {("a", 2)}, {("b", 1)}]
    expected = {("a", 2)}
    run = ranx.Run({"q": {"c0": 3.0, "c1": 2.0, "c2": 1.0}})
    qrels = ranx.Qrels({"q": {"c1": 1}})
    assert ranx.evaluate(qrels, run, "mrr") == metrics.reciprocal_rank(ranked, expected)


def test_unknown_item_id_raises_key_error(golden) -> None:
    with pytest.raises(KeyError):
        golden.by_id("nope")
