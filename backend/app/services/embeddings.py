import hashlib
import math
import re
from collections.abc import Sequence

EMBEDDING_DIM = 384


def deterministic_hash_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """
    Lightweight, deterministic 384-dim unit-norm embedding based on token hashing.
    Used in unit tests, offline seed generation, and when fastembed is unavailable.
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


class EmbeddingProvider:
    """Lazy wrapper around fastembed (ONNX) with deterministic hash fallback."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5", use_fastembed: bool = True):
        self.model_name = model_name
        self.use_fastembed = use_fastembed
        self._model = None

    def _get_model(self):
        if not self.use_fastembed:
            return None
        if self._model is None:
            try:
                from fastembed import TextEmbedding

                self._model = TextEmbedding(model_name=self.model_name)
            except (ImportError, RuntimeError, OSError):
                self._model = False
        return self._model if self._model is not False else None

    def embed_text(self, text: str) -> list[float]:
        model = self._get_model()
        if model is None:
            return deterministic_hash_embedding(text, EMBEDDING_DIM)
        vectors = list(model.embed([text]))
        return [float(x) for x in vectors[0]]

    def embed_batch(self, texts: Sequence[str]) -> list[list[float]]:
        model = self._get_model()
        if model is None:
            return [deterministic_hash_embedding(t, EMBEDDING_DIM) for t in texts]
        return [[float(x) for x in v] for v in model.embed(list(texts))]
