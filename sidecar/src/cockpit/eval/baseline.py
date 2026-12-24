from pathlib import Path

from pydantic import BaseModel

from cockpit.eval.runner import EvalResults

BASELINE_VERSION = 1
DEFAULT_TOLERANCE = 0.02
RECALL_K = 5
PRECISION = 6


class Baseline(BaseModel):
    schema_version: int = BASELINE_VERSION
    metrics: dict[str, float | None]


class Change(BaseModel):
    metric: str
    before: float | None
    after: float | None
    delta: float | None
    regressed: bool


def rounded(value: float | None) -> float | None:
    return None if value is None else round(value, PRECISION)


def headline(results: EvalResults) -> dict[str, float | None]:
    page = results.retrieval.overall.page
    answers = results.answers
    return {
        f"recall_at_{RECALL_K}": rounded(page.recall.get(RECALL_K)),
        "mrr": rounded(page.mrr),
        "faithfulness": rounded(answers.aggregate.faithfulness),
        "citation_precision": rounded(answers.aggregate.precision),
        "page_grounding": rounded(answers.aggregate.page_grounding),
        "refusal_accuracy": rounded(answers.aggregate.refusal_accuracy),
        "question_similarity": rounded(answers.relevance_summary.question_similarity),
        "reference_similarity": rounded(answers.relevance_summary.reference_similarity),
    }


def make_baseline(results: EvalResults) -> Baseline:
    return Baseline(metrics=headline(results))


def compare(baseline: Baseline, results: EvalResults, tolerance: float) -> list[Change]:
    current = headline(results)
    changes = []
    for metric, before in baseline.metrics.items():
        after = current.get(metric)
        delta = None if before is None or after is None else after - before
        lost = before is not None and after is None
        dropped = delta is not None and delta < -tolerance
        changes.append(
            Change(
                metric=metric, before=before, after=after, delta=delta, regressed=lost or dropped
            )
        )
    return changes


def regressions(changes: list[Change]) -> list[Change]:
    return [change for change in changes if change.regressed]


def load_baseline(path: Path) -> Baseline:
    return Baseline.model_validate_json(path.read_text(encoding="utf-8"))


def save_baseline(baseline: Baseline, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(baseline.model_dump_json(indent=2) + "\n", encoding="utf-8")
