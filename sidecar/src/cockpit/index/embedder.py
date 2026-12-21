import contextlib
import ctypes
import gc
import hashlib
import math
import re
import sys
import threading
from pathlib import Path
from typing import Protocol

WORD = re.compile(r"\w+")


class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


MAX_SEQ_TOKENS = 1024
IDLE_SECONDS = 300.0
QUERY_PROMPT = (
    "Instruct: Given a web search query, retrieve relevant passages that answer the query\nQuery:"
)
ONNX_REPOS = {"Qwen/Qwen3-Embedding-0.6B": "onnx-community/Qwen3-Embedding-0.6B-ONNX"}
ONNX_FILES = ("onnx/model_fp16.onnx", "onnx/model_fp16.onnx_data")


def return_freed_memory() -> None:
    if sys.platform.startswith("linux"):
        with contextlib.suppress(OSError):
            ctypes.CDLL("libc.so.6").malloc_trim(0)


class OnnxSession:
    def __init__(self, repo: str, cache_dir: Path) -> None:
        import onnxruntime
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        paths = [hf_hub_download(repo, name, cache_dir=str(cache_dir)) for name in ONNX_FILES]
        self.tokenizer = Tokenizer.from_file(
            hf_hub_download(repo, "tokenizer.json", cache_dir=str(cache_dir))
        )
        self.pad_id = self.tokenizer.token_to_id("<|endoftext|>")
        options = onnxruntime.SessionOptions()
        options.enable_cpu_mem_arena = False
        self.session = onnxruntime.InferenceSession(
            paths[0], options, providers=onnxruntime.get_available_providers()
        )
        self.inputs = self.session.get_inputs()

    def encode(self, texts: list[str], dim: int):
        import numpy

        ids = [self.tokenizer.encode(text).ids[-MAX_SEQ_TOKENS:] for text in texts]
        width = max(len(row) for row in ids)
        tokens = numpy.array([[self.pad_id] * (width - len(row)) + row for row in ids])
        mask = numpy.array([[0] * (width - len(row)) + [1] * len(row) for row in ids])
        feed = {"input_ids": tokens, "attention_mask": mask}
        for item in self.inputs:
            if item.name == "position_ids":
                feed[item.name] = numpy.maximum(mask.cumsum(1) - 1, 0)
            elif item.name.startswith("past_key_values"):
                heads, size = item.shape[1], item.shape[3]
                feed[item.name] = numpy.zeros((len(texts), heads, 0, size), dtype=numpy.float16)
        hidden = self.session.run(["last_hidden_state"], feed)[0][:, -1, :dim]
        hidden = hidden.astype(numpy.float32)
        return hidden / numpy.linalg.norm(hidden, axis=1, keepdims=True)


class QwenEmbedder:
    def __init__(
        self,
        model_id: str,
        dim: int,
        batch_size: int,
        cache_dir: Path,
        idle_seconds: float = IDLE_SECONDS,
    ) -> None:
        if model_id not in ONNX_REPOS:
            raise ValueError(f"No ONNX build known for {model_id}")
        self.repo = ONNX_REPOS[model_id]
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
                self.session = OnnxSession(self.repo, self.cache_dir)
            vectors = []
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start : start + self.batch_size]
                vectors.extend(self.session.encode(batch, self.dim).tolist())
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
        return self.run(texts) if texts else []

    def embed_query(self, text: str) -> list[float]:
        return self.run([QUERY_PROMPT + text])[0]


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
