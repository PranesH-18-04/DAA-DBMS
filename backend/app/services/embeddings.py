import hashlib
import math
import os
import re
from collections.abc import Sequence
from functools import lru_cache

EMBEDDING_DIM = 384
FASTEMBED_DOWNLOAD_SIZE_MB = 67  # BAAI/bge-small-en-v1.5 quantized ONNX (~67 MB on first run)
HASH_MODEL_NAME = "deterministic-hash-384"


def deterministic_hash_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """
    Lightweight, deterministic 384-dim unit-norm embedding based on token hashing.
    Used in unit tests and when fastembed is unavailable or fails download.
    """
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9_+#.-]+", text.lower())
    if not tokens:
        vec[0] = 1.0
        return vec

    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        idx = int.from_bytes(digest[:4], "little") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        weight = 1.0 + (digest[5] / 255.0) * 0.5
        vec[idx] += sign * weight

    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(float(a) * float(b) for a, b in zip(vec_a, vec_b, strict=True))
    na = math.sqrt(sum(float(a) * float(a) for a in vec_a))
    nb = math.sqrt(sum(float(b) * float(b) for b in vec_b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


class EmbeddingProvider:
    """
    Lazy wrapper around fastembed (ONNX, ~67 MB download on first run) with
    deterministic hash-embedding fallback if offline, missing, or download fails.
    """

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5", use_fastembed: bool = True):
        self.model_name = model_name
        self.use_fastembed = use_fastembed
        self._model = None
        self.fallback_active: bool = False
        self.fallback_reason: str | None = None

    @property
    def active_model_name(self) -> str:
        return HASH_MODEL_NAME if self.fallback_active else self.model_name

    def _get_model(self):
        if not self.use_fastembed:
            self.fallback_active = True
            self.fallback_reason = "Hash-embedding mode active (fastembed disabled)."
            return None
        if self._model is None:
            try:
                os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
                os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
                from fastembed import TextEmbedding

                self._model = TextEmbedding(model_name=self.model_name)
                self.fallback_active = False
                self.fallback_reason = None
            except (ImportError, RuntimeError, OSError, ConnectionError, TimeoutError, ValueError) as exc:
                self._model = False
                self.fallback_active = True
                self.fallback_reason = (
                    f"fastembed ({self.model_name}, ~{FASTEMBED_DOWNLOAD_SIZE_MB} MB first-run download) "
                    f"unavailable ({type(exc).__name__}); using deterministic hash-embedding fallback."
                )
        return self._model if self._model is not False else None

    def embed_with_metadata(self, text: str) -> tuple[list[float], str, str | None]:
        model = self._get_model()
        if model is None:
            return deterministic_hash_embedding(text, EMBEDDING_DIM), HASH_MODEL_NAME, self.fallback_reason
        try:
            vectors = list(model.embed([text]))
            return [float(x) for x in vectors[0]], self.model_name, None
        except (RuntimeError, OSError, ConnectionError, TimeoutError, ValueError) as exc:
            self._model = False
            self.fallback_active = True
            self.fallback_reason = (
                f"fastembed inference failed ({type(exc).__name__}); "
                "using deterministic hash-embedding fallback."
            )
            return deterministic_hash_embedding(text, EMBEDDING_DIM), HASH_MODEL_NAME, self.fallback_reason

    def embed_with_status(self, text: str) -> tuple[list[float], str | None]:
        vec, _, warning = self.embed_with_metadata(text)
        return vec, warning

    def embed_text(self, text: str) -> list[float]:
        vec, _ = self.embed_with_status(text)
        return vec

    def embed_batch_with_metadata(
        self, texts: Sequence[str]
    ) -> tuple[list[list[float]], str, str | None]:
        model = self._get_model()
        if model is None:
            return (
                [deterministic_hash_embedding(t, EMBEDDING_DIM) for t in texts],
                HASH_MODEL_NAME,
                self.fallback_reason,
            )
        try:
            vecs = [[float(x) for x in v] for v in model.embed(list(texts))]
            return vecs, self.model_name, None
        except (RuntimeError, OSError, ConnectionError, TimeoutError, ValueError) as exc:
            self._model = False
            self.fallback_active = True
            self.fallback_reason = (
                f"fastembed batch inference failed ({type(exc).__name__}); "
                "using deterministic hash-embedding fallback."
            )
            return (
                [deterministic_hash_embedding(t, EMBEDDING_DIM) for t in texts],
                HASH_MODEL_NAME,
                self.fallback_reason,
            )

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        vecs, _, _ = self.embed_batch_with_metadata(texts)
        return vecs


@lru_cache(maxsize=4)
def get_shared_embedding_provider(model_name: str = "BAAI/bge-small-en-v1.5") -> EmbeddingProvider:
    return EmbeddingProvider(model_name=model_name, use_fastembed=True)
