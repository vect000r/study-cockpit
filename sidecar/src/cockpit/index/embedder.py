import contextlib
import ctypes
import gc
import hashlib
import math
import re
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

WORD = re.compile(r"\w+")


class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


MAX_SEQ_TOKENS = 1024
IDLE_SECONDS = 300.0
DEFAULT_MODEL = "google/embeddinggemma-2"
QUERY_PROMPT = (
    "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:"
)


@dataclass(frozen=True)
class ModelSpec:
    repo: str
    files: tuple[str, ...]
    pooling: str
    pad_token: str
    left_padding: bool
    document_prefix: str = ""
    query_prefix: str = ""


MODELS = {
    # Apache-2.0, 4-bit ONNX build: under 500 MB of memory and three times faster
    # than Qwen on a laptop CPU, with nearly the same retrieval quality in Polish and English.
    "google/embeddinggemma-2": ModelSpec(
        repo="onnx-community/embeddinggemma-2-ONNX",
        files=("onnx/model_q4.onnx", "onnx/model_q4.onnx_data"),
        pooling="sentence_embedding",
        pad_token="<pad>",
        left_padding=False,
        document_prefix="title: none | text: ",
        query_prefix="task: search result | query: ",
    ),
    "Qwen/Qwen3-Embedding-0.6B": ModelSpec(
        repo="onnx-community/Qwen3-Embedding-0.6B-ONNX",
        files=("onnx/model_fp16.onnx", "onnx/model_fp16.onnx_data"),
        pooling="last_token",
        pad_token="<|endoftext|>",
        left_padding=True,
        query_prefix=QUERY_PROMPT,
    ),
}


def return_freed_memory() -> None:
    if sys.platform.startswith("linux"):
        with contextlib.suppress(OSError):
            ctypes.CDLL("libc.so.6").malloc_trim(0)


class OnnxSession:
    def __init__(self, spec: ModelSpec, cache_dir: Path) -> None:
        import onnxruntime
        from huggingface_hub import hf_hub_download

        self.spec = spec
        paths = [hf_hub_download(spec.repo, name, cache_dir=str(cache_dir)) for name in spec.files]
        self.tokenizer = load_tokenizer(
            hf_hub_download(spec.repo, "tokenizer.json", cache_dir=str(cache_dir))
        )
        self.pad_id = self.tokenizer.token_to_id(spec.pad_token) or 0
        options = onnxruntime.SessionOptions()
        options.enable_cpu_mem_arena = False
        self.session = onnxruntime.InferenceSession(
            paths[0], options, providers=onnxruntime.get_available_providers()
        )
        self.inputs = self.session.get_inputs()

    def encode(self, texts: list[str], dim: int):
        import numpy

        rows = [self.tokenizer.encode(text).ids for text in texts]
        if self.spec.left_padding:
            rows = [row[-MAX_SEQ_TOKENS:] for row in rows]
        else:
            rows = [row[:MAX_SEQ_TOKENS] for row in rows]
        width = max(len(row) for row in rows)
        padding = [[self.pad_id] * (width - len(row)) for row in rows]
        if self.spec.left_padding:
            tokens = numpy.array([pad + row for pad, row in zip(padding, rows, strict=True)])
            mask = numpy.array([[0] * (width - len(row)) + [1] * len(row) for row in rows])
        else:
            tokens = numpy.array([row + pad for pad, row in zip(padding, rows, strict=True)])
            mask = numpy.array([[1] * len(row) + [0] * (width - len(row)) for row in rows])
        feed = {"input_ids": tokens, "attention_mask": mask}
        for item in self.inputs:
            if item.name == "position_ids":
                feed[item.name] = numpy.maximum(mask.cumsum(1) - 1, 0)
            elif item.name.startswith("past_key_values"):
                heads, size = item.shape[1], item.shape[3]
                dtype = numpy.float16 if "float16" in item.type else numpy.float32
                feed[item.name] = numpy.zeros((len(texts), heads, 0, size), dtype=dtype)
            elif item.name.endswith("_features"):
                # Multimodal builds take image or audio features; text needs none.
                feed[item.name] = numpy.zeros((0, item.shape[-1]), dtype=numpy.float32)
        if self.spec.pooling == "sentence_embedding":
            hidden = self.session.run(["sentence_embedding"], feed)[0][:, :dim]
        else:
            hidden = self.session.run(["last_hidden_state"], feed)[0][:, -1, :dim]
        hidden = hidden.astype(numpy.float32)
        return hidden / numpy.linalg.norm(hidden, axis=1, keepdims=True)


def load_tokenizer(path: str):
    from tokenizers import Tokenizer

    return Tokenizer.from_file(path)


class OnnxEmbedder:
    def __init__(
        self,
        model_id: str,
        dim: int,
        batch_size: int,
        cache_dir: Path,
        idle_seconds: float = IDLE_SECONDS,
    ) -> None:
        if model_id not in MODELS:
            raise ValueError(f"No ONNX build known for {model_id}")
        self.spec = MODELS[model_id]
        self.dim = dim
        self.batch_size = batch_size
        self.cache_dir = cache_dir
        self.idle_seconds = idle_seconds
        self.lock = threading.Lock()
        self.session: OnnxSession | None = None
        self.timer: threading.Timer | None = None

    def run(self, texts: list[str]) -> list[list[float]]:
        with self.lock:
            if self.timer is not None:
                self.timer.cancel()
            if self.session is None:
                self.session = OnnxSession(self.spec, self.cache_dir)
            # Similar lengths share a batch, so little time goes into padding.
            order = sorted(range(len(texts)), key=lambda index: len(texts[index]))
            vectors: list[list[float]] = [[] for _ in texts]
            for start in range(0, len(order), self.batch_size):
                picked = order[start : start + self.batch_size]
                encoded = self.session.encode([texts[index] for index in picked], self.dim)
                for index, vector in zip(picked, encoded.tolist(), strict=True):
                    vectors[index] = vector
            self.timer = threading.Timer(self.idle_seconds, self.release)
            self.timer.daemon = True
            self.timer.start()
            return vectors

    def release(self) -> None:
        with self.lock:
            if self.timer is not None:
                self.timer.cancel()
            self.session = None
        gc.collect()
        return_freed_memory()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        prefix = self.spec.document_prefix
        return self.run([prefix + text for text in texts]) if texts else []

    def embed_query(self, text: str) -> list[float]:
        return self.run([self.spec.query_prefix + text])[0]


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
