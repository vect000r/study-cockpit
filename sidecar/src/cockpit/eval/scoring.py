from pydantic import BaseModel

from cockpit.citations.models import AnswerStatus
from cockpit.citations.parser import parse_answer
from cockpit.eval.answers import ItemRun
from cockpit.eval.models import GoldenItem


class ItemScore(BaseModel):
    item_id: str
    answerable: bool
    refused: bool | None = None
    faithfulness: float | None = None
    precision: float | None = None
    page_grounding: float | None = None
    refusal_correct: bool | None = None
    error: str | None = None


class Confusion(BaseModel):
    answered: int = 0
    false_refusals: int = 0
    correct_refusals: int = 0
    missed_refusals: int = 0


class Aggregate(BaseModel):
    items: int
    errors: int
    faithfulness: float | None
    precision: float | None
    page_grounding: float | None
    refusal_accuracy: float | None
    confusion: Confusion


def ratio(part: int, whole: int) -> float | None:
    return part / whole if whole else None


def mean(values: list[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    return sum(present) / len(present) if present else None


def citation_page_hit(
    chunk_id: str, pages: set[int], expected: set[tuple[str, int]], docs: dict[str, str]
) -> bool:
    name = docs.get(chunk_id.rsplit(":", 1)[0])
    return any((name, page) in expected for page in pages)


def score_item(item: GoldenItem, run: ItemRun, docs: dict[str, str]) -> ItemScore:
    score = ItemScore(item_id=item.id, answerable=item.answerable, error=run.error)
    if run.result is None:
        return score
    result = run.result
    refused = result.status == AnswerStatus.refused
    score.refused = refused
    score.refusal_correct = refused != item.answerable
    cited = [segment for segment in result.segments if segment.citations]
    score.faithfulness = ratio(len(cited), len(cited) + len(result.dropped))
    markers = [
        marker
        for sentence in (parse_answer(run.draft).sentences if run.draft else [])
        for marker in sentence.markers
    ]
    passing = sum(len(segment.citations) for segment in result.segments)
    score.precision = ratio(passing, len(markers))
    expected = {(target.doc, page) for target in item.expected for page in target.pages}
    citations = [citation for segment in result.segments for citation in segment.citations]
    grounded = 0
    for citation in citations:
        pages = {location.page for location in citation.locations if location.page is not None}
        grounded += citation_page_hit(citation.chunk_id, pages, expected, docs)
    score.page_grounding = ratio(grounded, len(citations)) if item.answerable else None
    return score


def aggregate(scores: list[ItemScore]) -> Aggregate:
    confusion = Confusion()
    for score in scores:
        if score.refused is None:
            continue
        if score.answerable:
            confusion.false_refusals += score.refused
            confusion.answered += not score.refused
        else:
            confusion.correct_refusals += score.refused
            confusion.missed_refusals += not score.refused
    decided = [score for score in scores if score.refusal_correct is not None]
    return Aggregate(
        items=len(scores),
        errors=sum(score.error is not None for score in scores),
        faithfulness=mean([score.faithfulness for score in scores]),
        precision=mean([score.precision for score in scores]),
        page_grounding=mean([score.page_grounding for score in scores]),
        refusal_accuracy=ratio(sum(bool(score.refusal_correct) for score in decided), len(decided)),
        confusion=confusion,
    )


def score_runs(
    items: list[GoldenItem], runs: list[ItemRun], docs: dict[str, str]
) -> tuple[list[ItemScore], Aggregate]:
    by_id = {item.id: item for item in items}
    scores = [score_item(by_id[run.item_id], run, docs) for run in runs]
    return scores, aggregate(scores)
