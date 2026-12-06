from __future__ import annotations

import hashlib
import json
import math
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from .config import Settings
from .text import tokenize


LOCAL_DIMENSION = 384
LOCAL_SOURCE = "local_hash_v1"


@dataclass
class EmbeddingResult:
    vectors: list[list[float]]
    source: str
    warning: str | None = None


def _bucket(token: str) -> tuple[int, float]:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    value = int.from_bytes(digest, "big")
    return value % LOCAL_DIMENSION, 1.0 if (value >> 63) & 1 else -1.0


def local_embedding(text: str) -> list[float]:
    vector = [0.0] * LOCAL_DIMENSION
    tokens = tokenize(text)
    counts = {}
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    for token, count in counts.items():
        index, sign = _bucket(token)
        weight = 1.0 + math.log(count)
        vector[index] += sign * weight
    norm = math.sqrt(sum(value * value for value in vector))
    if norm:
        vector = [value / norm for value in vector]
    return vector


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    return sum(a * b for a, b in zip(left, right))


def embedding_configured(settings: Settings) -> bool:
    return bool(
        settings.embedding_base_url
        and settings.embedding_api_key
        and settings.embedding_model
    )


def _api_embeddings(texts: list[str], settings: Settings) -> list[list[float]]:
    vectors: list[list[float]] = []
    for start in range(0, len(texts), 64):
        batch = texts[start : start + 64]
        payload = {
            "model": settings.embedding_model,
            "input": batch,
        }
        request = urllib.request.Request(
            f"{settings.embedding_base_url}/embeddings",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {settings.embedding_api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request,
                timeout=settings.embedding_timeout_seconds,
            ) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Embedding 服务不可用：{exc}") from exc
        items = data.get("data") if isinstance(data, dict) else None
        if not isinstance(items, list) or len(items) != len(batch):
            raise RuntimeError("Embedding 服务返回格式不正确")
        items.sort(key=lambda item: item.get("index", 0))
        for item in items:
            vector = item.get("embedding")
            if not isinstance(vector, list) or not vector:
                raise RuntimeError("Embedding 服务返回空向量")
            vectors.append([float(value) for value in vector])
    return vectors


def embed_texts(texts: list[str], settings: Settings) -> EmbeddingResult:
    if embedding_configured(settings):
        try:
            return EmbeddingResult(
                vectors=_api_embeddings(texts, settings),
                source=f"api:{settings.embedding_model}",
            )
        except RuntimeError as exc:
            return EmbeddingResult(
                vectors=[local_embedding(text) for text in texts],
                source=LOCAL_SOURCE,
                warning=str(exc) + "，已降级为本地哈希向量",
            )
    return EmbeddingResult(
        vectors=[local_embedding(text) for text in texts],
        source=LOCAL_SOURCE,
    )

