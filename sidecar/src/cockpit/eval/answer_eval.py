from pydantic import BaseModel

from cockpit.eval.answers import EvalSession, ItemRun
from cockpit.eval.judge import ItemJudgement, JudgeSummary, judge_all
from cockpit.eval.models import GoldenItem
from cockpit.eval.relevance import ItemRelevance, RelevanceSummary, score_all
from cockpit.eval.scoring import Aggregate, ItemScore, score_runs
from cockpit.llm.backend import ChatBackend


class AnswerEval(BaseModel):
    runs: list[ItemRun]
    scores: list[ItemScore]
    aggregate: Aggregate
    relevance: list[ItemRelevance]
    relevance_summary: RelevanceSummary
    judgements: list[ItemJudgement] = []
    judge_summary: JudgeSummary | None = None


async def evaluate_answers(
    session: EvalSession,
    items: list[GoldenItem],
    limit: int | None = None,
    judge: ChatBackend | None = None,
) -> AnswerEval:
    chosen = items if limit is None else items[: max(0, limit)]
    runs = await session.run_all(chosen)
    scores, aggregate = score_runs(chosen, runs, session.doc_names())
    relevance, relevance_summary = score_all(chosen, runs, session.embedder)
    result = AnswerEval(
        runs=runs,
        scores=scores,
        aggregate=aggregate,
        relevance=relevance,
        relevance_summary=relevance_summary,
    )
    if judge is not None:
        result.judgements, result.judge_summary = await judge_all(chosen, runs, judge)
    return result
