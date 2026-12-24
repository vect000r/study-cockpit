from cockpit.eval.acse_eval import AcseEval
from cockpit.eval.baseline import RECALL_K, Change, headline
from cockpit.eval.retrieval import Aggregate
from cockpit.eval.runner import EvalResults

WORST = 5
SHORT_SHA = 7
ABSENT = "n/a"

LABELS = {
    f"recall_at_{RECALL_K}": f"Recall@{RECALL_K}",
    "mrr": "MRR",
    "faithfulness": "Citation faithfulness",
    "citation_precision": "Citation precision",
    "page_grounding": "Page grounding",
    "refusal_accuracy": "Refusal accuracy",
    "question_similarity": "Relevance to question (similarity proxy)",
    "reference_similarity": "Relevance to reference (similarity proxy)",
}


def number(value: float | None) -> str:
    return ABSENT if value is None else f"{value:.3f}"


def arrow(change: Change | None) -> str:
    if change is None or change.delta is None:
        return ""
    if change.delta > 0:
        return f"↑ {change.delta:+.3f}"
    if change.delta < 0:
        return f"↓ {change.delta:+.3f}"
    return "= 0.000"


def problems(results: EvalResults, item_id: str) -> list[str]:
    found = []
    ranked = {item.id: item for item in results.retrieval.items}.get(item_id)
    if ranked is not None:
        rank = ranked.page.rank
        if rank is None:
            found.append("expected page not retrieved")
        elif rank > RECALL_K:
            found.append(f"first relevant chunk at rank {rank}")
    score = {entry.item_id: entry for entry in results.answers.scores}.get(item_id)
    if score is None:
        return found
    if score.error:
        found.append(f"error {score.error}")
    if score.refusal_correct is False:
        found.append("false refusal" if score.answerable else "missed refusal")
    for label, value in (
        ("faithfulness", score.faithfulness),
        ("citation precision", score.precision),
        ("page grounding", score.page_grounding),
    ):
        if value is not None and value < 1.0:
            found.append(f"{label} {value:.2f}")
    return found


def worst_items(results: EvalResults) -> list[tuple[str, list[str]]]:
    retrieved = {item.id for item in results.retrieval.items}
    ids = sorted(retrieved | {score.item_id for score in results.answers.scores})
    flagged = [(item_id, problems(results, item_id)) for item_id in ids]
    flagged = [entry for entry in flagged if entry[1]]
    flagged.sort(key=lambda entry: (-len(entry[1]), entry[0]))
    return flagged[:WORST]


def breakdown(title: str, groups: dict[str, Aggregate]) -> list[str]:
    lines = [f"## {title}", "", "| Group | Items | Recall@5 | MRR |", "| --- | --- | --- | --- |"]
    for name, group in groups.items():
        recall = group.page.recall.get(RECALL_K)
        lines.append(f"| {name} | {group.count} | {number(recall)} | {number(group.page.mrr)} |")
    return [*lines, ""]


def percent(value: float | None) -> str:
    return ABSENT if value is None else f"{value:.0%}"


def acse_section(acse: AcseEval) -> list[str]:
    return [
        "## ACSE",
        "",
        "| Measure | Value |",
        "| --- | --- |",
        f"| AUROC of adjusted uncertainty against errors | {number(acse.auroc)} |",
        f"| Questions scored | {acse.scored} with {acse.samples} samples each |",
        f"| Returned answer correct | {percent(acse.correct_rate)} |",
        f"| Accepted at alpha {acse.alpha} | {percent(acse.accept_rate)} |",
        f"| Error rate among accepted | {percent(acse.selective_risk)} |",
        f"| Mean prediction set size | {number(acse.mean_set_size)} |",
        "",
    ]


def render(results: EvalResults, changes: list[Change] | None = None) -> str:
    current = headline(results)
    by_metric = {change.metric: change for change in changes or []}
    meta = results.meta
    lines = [
        "# RAG evaluation",
        "",
        f"Commit {meta.git_sha[:SHORT_SHA]}, embedder {meta.embedder}, backend {meta.backend}, "
        f"{meta.date}",
        "",
        "## Headline",
        "",
        "| Metric | Value | Change |",
        "| --- | --- | --- |",
    ]
    for key, label in LABELS.items():
        lines.append(f"| {label} | {number(current.get(key))} | {arrow(by_metric.get(key))} |")
    lines.append("")
    lines += breakdown("By language", results.retrieval.by_lang)
    lines += breakdown("By tag", results.retrieval.by_tag)
    if results.acse is not None:
        lines += acse_section(results.acse)
    lines += ["## Worst items", ""]
    worst = worst_items(results)
    lines += [f"- {item_id}: {'; '.join(reasons)}" for item_id, reasons in worst] or ["- none"]
    failed = [change.metric for change in changes or [] if change.regressed]
    if changes is not None:
        lines += ["", f"Regressions: {', '.join(failed) if failed else 'none'}"]
    return "\n".join(lines) + "\n"
