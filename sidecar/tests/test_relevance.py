import pytest

from cockpit.citations.models import AnswerResult, AnswerStatus, Segment
from cockpit.config.store import Config
from cockpit.eval.answers import ItemRun
from cockpit.eval.models import GoldenItem
from cockpit.eval.relevance import LABEL, cosine, score_all, score_relevance, summarise
from cockpit.index.embedder import HashEmbedder, OnnxEmbedder
from cockpit.settings import Settings


def item(question: str, reference: str, answerable: bool = False) -> GoldenItem:
    return GoldenItem(
        id="x",
        question=question,
        lang="en",
        scope="Demo",
        answerable=answerable,
        reference_answer=reference,
    )


def run_with(*texts: str) -> ItemRun:
    segments = [Segment(text=text, citations=[]) for text in texts]
    result = AnswerResult(status=AnswerStatus.answered, segments=segments, dropped=[])
    return ItemRun(item_id="x", result=result)


def test_cosine_handles_identical_orthogonal_and_zero_vectors() -> None:
    assert cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)
    assert cosine([0.0, 0.0], [1.0, 0.0]) is None


def test_identical_text_scores_one_and_scores_are_deterministic() -> None:
    target = item("Bayes theorem reverses conditional probability", "Bayes theorem reverses it")
    answer = run_with("Bayes theorem reverses it")
    first = score_relevance(target, answer, HashEmbedder())
    second = score_relevance(target, answer, HashEmbedder())
    assert first == second
    assert first.reference_similarity == pytest.approx(1.0)
    assert 0.0 < first.question_similarity < 1.0


def test_unrelated_answers_score_lower_than_related_ones() -> None:
    target = item("How do sorting algorithms compare", "Quicksort and mergesort compare keys")
    related = score_relevance(target, run_with("Quicksort compare keys"), HashEmbedder())
    unrelated = score_relevance(target, run_with("Packets wait in router buffers"), HashEmbedder())
    assert related.reference_similarity > unrelated.reference_similarity
    assert related.question_similarity > unrelated.question_similarity


def test_refusals_failures_and_blank_answers_are_missing_not_zero() -> None:
    target = item("q words here", "reference words here")
    refusal = ItemRun(
        item_id="x",
        result=AnswerResult(status=AnswerStatus.refused, segments=[], dropped=[]),
    )
    for run in (refusal, ItemRun(item_id="x", error="no_answer"), run_with("   ")):
        score = score_relevance(target, run, HashEmbedder())
        assert score.question_similarity is None and score.reference_similarity is None


def test_summary_skips_missing_scores_and_carries_the_label() -> None:
    target = item("q words here", "reference words here")
    scores, summary = score_all(
        [target, target],
        [run_with("reference words here"), ItemRun(item_id="x", error="no_answer")],
        HashEmbedder(),
    )
    assert summary.scored == 1 and summary.label == LABEL
    assert summary.reference_similarity == pytest.approx(scores[0].reference_similarity)
    empty = summarise([])
    assert empty.scored == 0 and empty.question_similarity is None


@pytest.mark.slow
def test_onnx_embedder_ranks_the_related_answer_higher() -> None:
    config = Config()
    models = Settings().data_dir / "models"
    if not models.is_dir():
        pytest.skip("embedding model is not downloaded")
    embedder = OnnxEmbedder(config.embedding_model, Settings().embedding_dim, 1, models)
    target = item("Why is a rare condition hard to test for?", "Most positive tests are false")
    close = score_relevance(target, run_with("Most positive results are false alarms"), embedder)
    far = score_relevance(target, run_with("Packets wait in router buffers"), embedder)
    assert close.reference_similarity > far.reference_similarity
