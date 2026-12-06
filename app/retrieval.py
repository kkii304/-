from __future__ import annotations

import json
import math
import re
from collections import Counter
from typing import Any

from .embeddings import LOCAL_SOURCE, cosine_similarity, local_embedding
from .text import tokenize


def bm25_search(
    chunks: list[dict[str, Any]],
    question: str,
    top_k: int = 8,
) -> list[dict[str, Any]]:
    if not chunks:
        return []

    query_tokens = tokenize(question)
    query_counts = Counter(query_tokens)
    if not query_counts:
        return []

    parsed_chunks: list[tuple[dict[str, Any], list[str]]] = []
    for chunk in chunks:
        try:
            tokens = json.loads(chunk.get("search_tokens") or "[]")
        except json.JSONDecodeError:
            tokens = []
        parsed_chunks.append((chunk, tokens))

    total_docs = len(parsed_chunks)
    average_length = sum(len(tokens) for _, tokens in parsed_chunks) / max(total_docs, 1)
    doc_freq = Counter()
    for _, tokens in parsed_chunks:
        doc_freq.update(set(tokens))

    k1 = 1.5
    b = 0.75
    ranked: list[dict[str, Any]] = []
    compact_question = re.sub(r"\s+", "", question)

    for chunk, tokens in parsed_chunks:
        counts = Counter(tokens)
        score = 0.0
        for token, query_frequency in query_counts.items():
            frequency = counts.get(token, 0)
            if not frequency:
                continue
            idf = math.log(1 + (total_docs - doc_freq[token] + 0.5) / (doc_freq[token] + 0.5))
            denominator = frequency + k1 * (1 - b + b * len(tokens) / max(average_length, 1))
            score += idf * (frequency * (k1 + 1) / denominator) * (1 + math.log(query_frequency))

        compact_text = re.sub(r"\s+", "", chunk["text"])
        if len(compact_question) >= 2 and compact_question in compact_text:
            score += 3.0

        if score > 0:
            result = dict(chunk)
            result["score"] = round(score, 6)
            ranked.append(result)

    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[:top_k]


def hybrid_search(
    chunks: list[dict[str, Any]],
    question: str,
    *,
    query_embedding: list[float] | None = None,
    query_source: str = LOCAL_SOURCE,
    top_k: int = 8,
) -> list[dict[str, Any]]:
    lexical = bm25_search(chunks, question, top_k=max(top_k * 4, 30))
    lexical_rank = {item["id"]: rank for rank, item in enumerate(lexical, start=1)}

    if query_embedding is None:
        query_embedding = local_embedding(question)
        query_source = LOCAL_SOURCE

    vector_scored: list[tuple[float, dict[str, Any]]] = []
    for chunk in chunks:
        try:
            stored = chunk.get("embedding")
            vector = json.loads(stored) if isinstance(stored, str) and stored else []
        except json.JSONDecodeError:
            vector = []
        source = chunk.get("embedding_source") or LOCAL_SOURCE
        if source != query_source and query_source != LOCAL_SOURCE:
            score = 0.0
        else:
            if not vector:
                vector = local_embedding(
                    f"{chunk.get('document_name', '')}\n{chunk.get('text', '')}"
                )
            score = cosine_similarity(query_embedding, vector)
        if score > 0:
            vector_scored.append((score, chunk))
    vector_scored.sort(key=lambda item: item[0], reverse=True)
    vector_rank = {
        item[1]["id"]: rank for rank, item in enumerate(vector_scored[: max(top_k * 4, 30)], start=1)
    }

    merged: dict[str, dict[str, Any]] = {}
    for item in lexical:
        merged[item["id"]] = dict(item)
    for score, item in vector_scored:
        merged.setdefault(item["id"], dict(item))
    compact_question = re.sub(r"\s+", "", question)
    reranked = []
    for item in merged.values():
        rank_score = 0.0
        if item["id"] in lexical_rank:
            rank_score += 1.0 / (60 + lexical_rank[item["id"]])
        if item["id"] in vector_rank:
            rank_score += 0.85 / (60 + vector_rank[item["id"]])
        if len(compact_question) >= 2 and compact_question in re.sub(
            r"\s+", "", item.get("text", "")
        ):
            rank_score += 0.04
        item["score"] = round(rank_score, 8)
        item["lexical_rank"] = lexical_rank.get(item["id"])
        item["vector_rank"] = vector_rank.get(item["id"])
        reranked.append(item)
    reranked.sort(key=lambda item: item["score"], reverse=True)
    return reranked[:top_k]

