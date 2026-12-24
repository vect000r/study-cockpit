from dataclasses import dataclass

from pydantic import BaseModel

from cockpit.eval import acse, conformal, metrics
from cockpit.eval.acse import AcseParams, PromptScore, SoftClusters
from cockpit.eval.acse_samplers import Sampler
from cockpit.eval.models import GoldenItem
from cockpit.index.embedder import Embedder

MIN_SAMPLES = 2
TOO_FEW = "too_few_samples"


class AcseOptions(BaseModel):
    samples: int = 10
    alpha: float = 0.1
    tau_cos: float = 0.7
    params: AcseParams = AcseParams()


class AcseItem(BaseModel):
    item_id: str
    samples: int
    error: str | None = None
    score: PromptScore | None = None
    similarity: float | None = None
    correct: bool | None = None
    accepted: bool | None = None
    set_size: int | None = None


class AcseEval(BaseModel):
    samples: int
    epsilon: float
    gamma: float
    tau_cos: float
    alpha: float
    scored: int
    kappa: float | None = None
    tau_ref: float | None = None
    auroc: float | None = None
    correct_rate: float | None = None
    tau_hat: float | None = None
    q_hat: float | None = None
    accept_rate: float | None = None
    selective_risk: float | None = None
    mean_set_size: float | None = None
    items: list[AcseItem]


@dataclass
class Prepared:
    entry: AcseItem
    vectors: list[list[float]]
    reference: list[float]


def ratio(part: float, whole: float) -> float | None:
    return part / whole if whole else None


async def prepare(
    items: list[GoldenItem], sampler: Sampler, embedder: Embedder, options: AcseOptions
) -> tuple[list[AcseItem], list[Prepared]]:
    entries: list[AcseItem] = []
    usable: list[Prepared] = []
    for item in items:
        texts = await sampler.sample(item, options.samples)
        entry = AcseItem(item_id=item.id, samples=len(texts))
        entries.append(entry)
        if len(texts) < MIN_SAMPLES:
            entry.error = TOO_FEW
            continue
        vectors = embedder.embed_documents([*texts, item.reference_answer])
        usable.append(Prepared(entry=entry, vectors=vectors[:-1], reference=vectors[-1]))
    return entries, usable


def correctness(
    prepared: Prepared, soft: SoftClusters, tau_cos: float
) -> tuple[float, bool, list[bool]]:
    similarities = [acse.cosine(vector, prepared.reference) for vector in soft.vectors]
    flags = [similarity >= tau_cos for similarity in similarities]
    returned = acse.representative(soft)
    return similarities[returned], flags[returned], flags


def calibrate(
    scores: list[PromptScore],
    softs: list[SoftClusters],
    prompt_correct: list[bool],
    response_correct: list[list[bool]],
    alpha: float,
) -> tuple[float | None, float | None]:
    correct_prompts = [
        score.adjusted for score, ok in zip(scores, prompt_correct, strict=True) if ok
    ]
    tau_hat = conformal.conformal_threshold(correct_prompts, alpha)
    correct_responses = [
        acse.non_conformity(score.adjusted, phi)
        for score, soft, flags in zip(scores, softs, response_correct, strict=True)
        for phi, ok in zip(acse.response_conformity(soft), flags, strict=True)
        if ok
    ]
    return tau_hat, conformal.conformal_threshold(correct_responses, alpha)


def fill_items(
    usable: list[Prepared],
    softs: list[SoftClusters],
    scores: list[PromptScore],
    options: AcseOptions,
) -> tuple[list[bool], list[list[bool]]]:
    prompt_correct: list[bool] = []
    response_correct: list[list[bool]] = []
    for prepared, soft, score in zip(usable, softs, scores, strict=True):
        similarity, correct, flags = correctness(prepared, soft, options.tau_cos)
        prepared.entry.score = score
        prepared.entry.similarity = similarity
        prepared.entry.correct = correct
        prompt_correct.append(correct)
        response_correct.append(flags)
    return prompt_correct, response_correct


def apply_thresholds(
    usable: list[Prepared],
    softs: list[SoftClusters],
    scores: list[PromptScore],
    tau_hat: float | None,
    q_hat: float | None,
) -> None:
    for prepared, soft, score in zip(usable, softs, scores, strict=True):
        entry = prepared.entry
        entry.accepted = conformal.accepts(score.adjusted, tau_hat)
        conformities = acse.response_conformity(soft)
        members = [
            conformal.accepts(acse.non_conformity(score.adjusted, phi), q_hat)
            for phi in conformities
        ]
        entry.set_size = sum(members) if q_hat is not None else None


async def evaluate_acse(
    items: list[GoldenItem],
    sampler: Sampler,
    embedder: Embedder,
    options: AcseOptions,
    limit: int | None = None,
) -> AcseEval:
    chosen = [
        item for item in (items if limit is None else items[: max(0, limit)]) if item.answerable
    ]
    entries, usable = await prepare(chosen, sampler, embedder, options)
    result = AcseEval(
        samples=options.samples,
        epsilon=options.params.epsilon,
        gamma=options.params.gamma,
        tau_cos=options.tau_cos,
        alpha=options.alpha,
        scored=len(usable),
        items=entries,
    )
    if not usable:
        return result
    softs = [acse.soft_cluster(p.vectors, options.params.epsilon) for p in usable]
    constants, scores = acse.score_prompts(softs, options.params)
    prompt_correct, response_correct = fill_items(usable, softs, scores, options)
    tau_hat, q_hat = calibrate(scores, softs, prompt_correct, response_correct, options.alpha)
    apply_thresholds(usable, softs, scores, tau_hat, q_hat)
    accepted = [p.entry for p in usable if p.entry.accepted]
    result.kappa, result.tau_ref = constants.kappa, constants.tau_ref
    result.auroc = metrics.auroc([s.adjusted for s in scores], [not ok for ok in prompt_correct])
    result.correct_rate = ratio(sum(prompt_correct), len(usable))
    result.tau_hat, result.q_hat = tau_hat, q_hat
    result.accept_rate = ratio(len(accepted), len(usable))
    result.selective_risk = ratio(sum(not e.correct for e in accepted), len(accepted))
    sizes = [p.entry.set_size for p in usable if p.entry.set_size is not None]
    result.mean_set_size = ratio(sum(sizes), len(sizes))
    return result
