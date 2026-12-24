import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel, field_validator

from cockpit.eval.conformal import quantile

FEATURES = 5
WEIGHT_TOLERANCE = 1e-9
Vector = list[float]


class AcseParams(BaseModel):
    epsilon: float = 0.35
    gamma: float = 0.75
    weights: tuple[float, float, float, float, float] = (0.2, 0.2, 0.2, 0.2, 0.2)

    @field_validator("epsilon")
    @classmethod
    def epsilon_in_unit_interval(cls, value: float) -> float:
        if not 0 < value < 1:
            raise ValueError("epsilon must be between 0 and 1")
        return value

    @field_validator("gamma")
    @classmethod
    def gamma_at_least_half(cls, value: float) -> float:
        if not 0.5 <= value <= 1:
            raise ValueError("gamma must be between 0.5 and 1")
        return value

    @field_validator("weights")
    @classmethod
    def weights_sum_to_one(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        if any(weight < 0 for weight in value) or abs(sum(value) - 1) > WEIGHT_TOLERANCE:
            raise ValueError("weights must be non-negative and sum to 1")
        return value


class Constants(BaseModel):
    kappa: float
    tau_ref: float


class PromptScore(BaseModel):
    clusters: int
    dominant_size: int
    entropy: float
    centroid_distance: float
    dispersion: float
    sparsity: float
    margin: float
    brittleness: float
    inflation: float
    adjusted: float
    returned: int


@dataclass(frozen=True)
class SoftClusters:
    members: list[list[int]]
    centroids: list[Vector]
    affinity: list[list[float]]
    assignments: list[list[float]]
    mass: list[float]
    vectors: list[Vector]


def unit(vector: Sequence[float]) -> Vector:
    norm = math.sqrt(sum(value * value for value in vector))
    return [value / norm for value in vector] if norm > 0 else list(vector)


def dot(left: Sequence[float], right: Sequence[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    return dot(unit(left), unit(right))


def mean_vector(vectors: Sequence[Sequence[float]]) -> Vector:
    return [sum(column) / len(vectors) for column in zip(*vectors, strict=True)]


def average_linkage(vectors: Sequence[Sequence[float]], epsilon: float) -> list[list[int]]:
    clusters = [[index] for index in range(len(vectors))]
    distance = [[1 - dot(a, b) for b in vectors] for a in vectors]

    def linkage(left: list[int], right: list[int]) -> float:
        return sum(distance[i][j] for i in left for j in right) / (len(left) * len(right))

    while len(clusters) > 1:
        best = min(
            (
                (linkage(clusters[a], clusters[b]), a, b)
                for a in range(len(clusters))
                for b in range(a + 1, len(clusters))
            ),
            key=lambda candidate: candidate[0],
        )
        if best[0] > epsilon:
            break
        _, a, b = best
        clusters[a] = sorted(clusters[a] + clusters[b])
        del clusters[b]
    return sorted(clusters)


def soft_cluster(vectors: Sequence[Sequence[float]], epsilon: float) -> SoftClusters:
    unit_vectors = [unit(vector) for vector in vectors]
    members = average_linkage(unit_vectors, epsilon)
    centroids = [mean_vector([unit_vectors[i] for i in group]) for group in members]
    affinity = [
        [(1 + cosine(vector, centroid)) / 2 for centroid in centroids] for vector in unit_vectors
    ]
    assignments = [[value / sum(row) for value in row] for row in affinity]
    count = len(unit_vectors)
    mass = [sum(row[k] for row in assignments) / count for k in range(len(members))]
    return SoftClusters(members, centroids, affinity, assignments, mass, unit_vectors)


def argmax(values: Sequence[float]) -> int:
    return max(range(len(values)), key=lambda index: (values[index], -index))


def semantic_entropy(mass: Sequence[float]) -> float:
    return -sum(p * math.log(p) for p in mass if p > 0)


def normalised_entropy(soft: SoftClusters) -> float:
    clusters = len(soft.members)
    if clusters < 2:
        return 0.0
    return semantic_entropy(soft.mass) / math.log(clusters)


def dominant_cluster(soft: SoftClusters) -> int:
    return argmax(soft.mass)


def dominant_size(soft: SoftClusters) -> int:
    return len(soft.members[dominant_cluster(soft)])


def representative(soft: SoftClusters) -> int:
    k = dominant_cluster(soft)
    return argmax([row[k] for row in soft.assignments])


def reference_constants(softs: Sequence[SoftClusters], gamma: float) -> Constants:
    kappa = statistics.median(max(len(group) for group in soft.members) for soft in softs)
    tau_ref = quantile([normalised_entropy(soft) for soft in softs], gamma)
    return Constants(kappa=float(kappa), tau_ref=tau_ref)


def dispersion(soft: SoftClusters) -> float:
    k = dominant_cluster(soft)
    group = soft.members[k]
    total = sum(1 - cosine(soft.vectors[i], soft.centroids[k]) for i in group)
    return total / (2 * len(group))


def margin(entropy: float, tau_ref: float) -> float:
    if tau_ref <= 0:
        return 0.0
    return max(0.0, 1 - entropy / tau_ref)


def inflation(brittleness: float) -> float:
    return 2 / (2 - brittleness)


def adjusted_uncertainty(entropy: float, factor: float) -> float:
    return factor * entropy / (1 + (factor - 1) * entropy)


def score_prompt(soft: SoftClusters, constants: Constants, params: AcseParams) -> PromptScore:
    entropy = normalised_entropy(soft)
    k = dominant_cluster(soft)
    returned = representative(soft)
    size = dominant_size(soft)
    features = (
        entropy,
        1 - soft.affinity[returned][k],
        dispersion(soft),
        min(1.0, constants.kappa / size),
        margin(entropy, constants.tau_ref),
    )
    pairs = zip(params.weights, features, strict=True)
    brittleness = sum(weight * feature for weight, feature in pairs)
    factor = inflation(brittleness)
    return PromptScore(
        clusters=len(soft.members),
        dominant_size=size,
        entropy=entropy,
        centroid_distance=features[1],
        dispersion=features[2],
        sparsity=features[3],
        margin=features[4],
        brittleness=brittleness,
        inflation=factor,
        adjusted=adjusted_uncertainty(entropy, factor),
        returned=returned,
    )


def score_prompts(
    softs: Sequence[SoftClusters], params: AcseParams
) -> tuple[Constants, list[PromptScore]]:
    constants = reference_constants(softs, params.gamma)
    return constants, [score_prompt(soft, constants, params) for soft in softs]


def response_conformity(soft: SoftClusters) -> list[float]:
    best = [argmax(row) for row in soft.assignments]
    return [row[k] * soft.mass[k] for row, k in zip(soft.assignments, best, strict=True)]


def non_conformity(adjusted: float, conformity: float) -> float:
    return (adjusted + 1 - conformity) / 2
