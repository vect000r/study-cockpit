import math

from pydantic import BaseModel

from cockpit.citations.models import AnswerResult
from cockpit.eval.answers import ItemRun
from cockpit.eval.models import GoldenItem
from cockpit.index.embedder import Embedder

LABEL = "similarity proxy: cosine between embeddings, not a judgement of correctness"


class ItemRelevance(BaseModel):
    item_id: str
    question_similarity: float | None = None
    reference_similarity: float | None = None


class RelevanceSummary(BaseModel):
    label: str = LABEL
    scored: int
    question_similarity: float | None
    reference_similarity: float | None


def cosine(left: list[float], right: list[float]) -> float | None:
    norm = math.sqrt(sum(a * a for a in left)) * math.sqrt(sum(b * b for b in right))
    if norm == 0:
        return None
    return sum(a * b for a, b in zip(left, right, strict=True)) / norm


def verified_text(result: AnswerResult | None) -> str:
    if result is None:
        return ""
    return " ".join(segment.text.strip() for segment in result.segments).strip()


def score_relevance(item: GoldenItem, run: ItemRun, embedder: Embedder) -> ItemRelevance:
    score = ItemRelevance(item_id=item.id)
    answer = verified_text(run.result)
    if not answer:
        return score
    vector = embedder.embed_documents([answer, item.reference_answer])
    score.question_similarity = cosine(embedder.embed_query(item.question), vector[0])
    score.reference_similarity = cosine(vector[0], vector[1])
    return score


def mean(values: list[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    return sum(present) / len(present) if present else None


def summarise(scores: list[ItemRelevance]) -> RelevanceSummary:
    return RelevanceSummary(
        scored=sum(score.question_similarity is not None for score in scores),
        question_similarity=mean([score.question_similarity for score in scores]),
        reference_similarity=mean([score.reference_similarity for score in scores]),
    )


def score_all(
    items: list[GoldenItem], runs: list[ItemRun], embedder: Embedder
) -> tuple[list[ItemRelevance], RelevanceSummary]:
    by_id = {item.id: item for item in items}
    scores = [score_relevance(by_id[run.item_id], run, embedder) for run in runs]
    return scores, summarise(scores)
