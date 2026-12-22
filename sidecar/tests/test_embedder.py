import math

import pytest

from cockpit.index.embedder import DEFAULT_MODEL, MODELS, HashEmbedder, OnnxEmbedder

MODEL = DEFAULT_MODEL
CORPUS = [
    "Pierwsza zasada termodynamiki mówi, że energia wewnętrzna układu jest zachowana.",
    "Mitochondria wytwarzają ATP w procesie oddychania komórkowego.",
    "The Fourier transform decomposes a signal into its frequency components.",
    "Photosynthesis converts light into chemical energy stored in glucose.",
]


def dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def test_hash_embedder_is_deterministic_and_normalised():
    embedder = HashEmbedder(32)
    first = embedder.embed_documents(["energia i entropia", "inne słowa"])
    assert first == embedder.embed_documents(["energia i entropia", "inne słowa"])
    assert embedder.embed_query("energia i entropia") == first[0]
    assert len(first[0]) == embedder.dim == 32
    assert math.isclose(dot(first[0], first[0]), 1.0)


def test_hash_embedder_ranks_shared_words_higher():
    embedder = HashEmbedder()
    docs = embedder.embed_documents(CORPUS)
    query = embedder.embed_query("energia termodynamiki")
    scores = [dot(query, doc) for doc in docs]
    assert scores.index(max(scores)) == 0


@pytest.fixture(scope="module", params=sorted(MODELS))
def qwen(request, tmp_path_factory):
    return OnnxEmbedder(request.param, 768, 1, tmp_path_factory.mktemp("models"))


@pytest.mark.slow
def test_dimension_norm_and_query_prompt(qwen):
    vector = qwen.embed_query("zasada zachowania energii")
    assert qwen.dim == len(vector) == 768
    assert math.isclose(dot(vector, vector), 1.0, abs_tol=1e-2)
    document_vector = qwen.embed_documents(["zasada zachowania energii"])[0]
    assert dot(vector, document_vector) < 0.9999


@pytest.mark.slow
def test_multilingual_queries_rank_the_matching_chunk(qwen):
    docs = qwen.embed_documents(CORPUS)

    def ranking(query: str) -> list[int]:
        vector = qwen.embed_query(query)
        scores = [dot(vector, doc) for doc in docs]
        return sorted(range(len(CORPUS)), key=lambda index: -scores[index])

    assert ranking("Jak działa pierwsza zasada termodynamiki?")[0] == 0
    assert ranking("Which law says energy is conserved in a system?")[0] == 0
    assert ranking("w jaki sposób komórki produkują ATP")[0] == 1


class FakeSession:
    loads = 0

    def __init__(self, _repo, _cache):
        FakeSession.loads += 1

    def encode(self, texts, dim):
        import numpy

        return numpy.ones((len(texts), dim)) / math.sqrt(dim)


def test_model_loads_lazily_and_unloads_when_idle(monkeypatch, tmp_path):
    import time

    monkeypatch.setattr("cockpit.index.embedder.OnnxSession", FakeSession)
    FakeSession.loads = 0
    embedder = OnnxEmbedder(MODEL, 8, 2, tmp_path, idle_seconds=0.05)
    assert embedder.session is None
    assert len(embedder.embed_documents(["a", "b", "c"])) == 3
    assert FakeSession.loads == 1
    time.sleep(0.3)
    assert embedder.session is None
    embedder.embed_query("x")
    assert FakeSession.loads == 2
    embedder.release()
    assert embedder.session is None


def test_rejects_models_without_an_onnx_build(tmp_path):
    with pytest.raises(ValueError):
        OnnxEmbedder("other/model", 8, 2, tmp_path)
