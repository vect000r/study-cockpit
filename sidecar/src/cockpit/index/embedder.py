import hashlib
import math
import re
from pathlib import Path
from typing import Protocol

WORD = re.compile(r"\w+")


class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def pick_device() -> str:
    import torch

    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


MAX_SEQ_TOKENS = 1024


class QwenEmbedder:
    def __init__(self, model_id: str, dim: int, batch_size: int, cache_dir: Path) -> None:
        from sentence_transformers import SentenceTransformer

        self.dim = dim
        self.batch_size = batch_size
        import torch

        device = pick_device()
        model_kwargs = {"dtype": torch.float32} if device == "cpu" else {}
        self.model = SentenceTransformer(
            model_id,
            truncate_dim=dim,
            device=device,
            cache_folder=str(cache_dir),
            model_kwargs=model_kwargs,
        )
        self.model.max_seq_length = MAX_SEQ_TOKENS

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        prompt = "document" if "document" in self.model.prompts else None
        vectors = self.model.encode(
            texts,
            prompt_name=prompt,
            batch_size=self.batch_size,
            normalize_embeddings=True,
        )
        return vectors.tolist()

    def embed_query(self, text: str) -> list[float]:
        vector = self.model.encode(text, prompt_name="query", normalize_embeddings=True)
        return vector.tolist()


class HashEmbedder:
    def __init__(self, dim: int = 64) -> None:
        self.dim = dim

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for word in WORD.findall(text.lower()):
            digest = hashlib.sha256(word.encode("utf-8")).digest()
            vector[int.from_bytes(digest[:4], "big") % self.dim] += 1.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]
