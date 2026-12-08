from __future__ import annotations

import re
from typing import Any

from .config import Settings
from .llm import LlmUnavailable, generate_with_llm, llm_configured
from .embeddings import embed_texts
from .retrieval import hybrid_search


def normalize_answer_text(text: str) -> str:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    output: list[str] = []
    bullet_number = 0
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            if output and output[-1] != "":
                output.append("")
            continue
        if re.fullmatch(r"[-*_]{3,}", line):
            continue
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = (
            line.replace("**", "")
            .replace("*", "")
            .replace("__", "")
            .replace("`", "")
        )
        bullet = re.match(r"^[-*+]\s+(.+)$", line)
        if bullet:
            bullet_number += 1
            output.append(f"（{bullet_number}）{bullet.group(1).strip()}")
            continue
        if re.match(r"^[一二三四五六七八九十]+、", line) or re.match(
            r"^\d+\.\s*", line
        ):
            bullet_number = 0
        line = re.sub(r"^(\d+)\)\s*", r"\1. ", line)
        output.append(line)
    while output and output[-1] == "":
        output.pop()
    return "\n".join(output)


def _snippet(text: str, max_length: int = 520) -> str:
    compact = re.sub(r"\s+", " ", text).strip()
    if len(compact) <= max_length:
        return compact
    return compact[:max_length].rstrip() + "…"


def _retrieval_results(
    evidence: list[dict[str, Any]],
    citations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        {
            "id": citation["id"],
            "document_id": citation["document_id"],
            "document_name": citation["document_name"],
            "location": citation["location"],
            "text": evidence[index]["text"],
            "page_number": evidence[index].get("page_number"),
            "slide_number": evidence[index].get("slide_number"),
            "sheet_name": evidence[index].get("sheet_name"),
            "score": evidence[index].get("score"),
        }
        for index, citation in enumerate(citations)
    ]


def _combined_answer(
    retrieval_results: list[dict[str, Any]],
    expanded_answer: str,
) -> str:
    retrieval_text = "\n\n".join(
        f"[{item['id']}] {item['document_name']} · {item['location']}\n{item['text']}"
        for item in retrieval_results
    )
    return (
        f"【检索原文】\n{retrieval_text or '未检索到相关资料。'}"
        f"\n\n【模型补充回答】\n{expanded_answer}"
    )


def _extractive_answer(evidence: list[dict[str, Any]]) -> str:
    if not evidence:
        return "当前知识库中没有找到足够依据回答这个问题。"
    lines = ["以下是从你的知识库中检索到的相关内容："]
    for index, item in enumerate(evidence[:3], start=1):
        lines.append(f"{index}. {_snippet(item['text'])} [S{index}]")
    lines.append("\n当前未配置大模型，以上为本地检索结果，没有进行额外的语言生成。")
    return "\n".join(lines)


def prepare_answer_context(
    *,
    settings: Settings,
    chunks: list[dict[str, Any]],
    question: str,
    top_k: int,
) -> dict[str, Any]:
    embedding = embed_texts([question], settings)
    evidence = hybrid_search(
        chunks,
        question,
        query_embedding=embedding.vectors[0] if embedding.vectors else None,
        query_source=embedding.source,
        top_k=top_k,
    )
    citations = [
        {
            "id": f"S{index}",
            "document_id": item["document_id"],
            "document_name": item["document_name"],
            "location": item["location"],
            "text": item["text"],
            "page_number": item.get("page_number"),
            "slide_number": item.get("slide_number"),
            "sheet_name": item.get("sheet_name"),
            "score": item["score"],
        }
        for index, item in enumerate(evidence, start=1)
    ]
    return {
        "evidence": evidence,
        "citations": citations,
        "retrieval_results": _retrieval_results(evidence, citations),
        "warning": embedding.warning,
    }


def build_local_answer(evidence: list[dict[str, Any]]) -> str:
    return _extractive_answer(evidence)


def select_used_citations(
    answer: str,
    citations: list[dict[str, Any]],
    evidence: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    used_citations = {int(value) for value in re.findall(r"\[S(\d+)\]", answer)}
    valid_citations = [
        citation
        for index, citation in enumerate(citations, start=1)
        if index in used_citations
    ]
    if not valid_citations and evidence:
        answer = (
            answer.rstrip()
            + "\n\n资料依据：" + _snippet(evidence[0]["text"], max_length=420) + " [S1]"
        )
        valid_citations = citations[:1]
    return answer, valid_citations


def answer_question(
    *,
    settings: Settings,
    chunks: list[dict[str, Any]],
    question: str,
    top_k: int,
) -> dict[str, Any]:
    context = prepare_answer_context(
        settings=settings,
        chunks=chunks,
        question=question,
        top_k=top_k,
    )
    evidence = context["evidence"]
    citations = context["citations"]
    retrieval_results = context["retrieval_results"]
    embedding_warning = context["warning"]

    if not evidence:
        expanded_answer = "当前知识库中没有找到足够依据回答这个问题。"
        return {
            "answer": _combined_answer([], expanded_answer),
            "expanded_answer": expanded_answer,
            "retrieval_results": [],
            "mode": "strict",
            "generated_by": "none",
            "model": None,
            "citations": [],
            "warning": embedding_warning,
        }

    if not llm_configured(settings):
        expanded_answer = normalize_answer_text(_extractive_answer(evidence))
        return {
            "answer": _combined_answer(retrieval_results, expanded_answer),
            "expanded_answer": expanded_answer,
            "retrieval_results": retrieval_results,
            "mode": "strict",
            "generated_by": "local_extractive",
            "model": None,
            "citations": citations,
            "warning": embedding_warning,
        }

    try:
        result = generate_with_llm(settings=settings, question=question, evidence=evidence)
        result.answer, valid_citations = select_used_citations(
            normalize_answer_text(result.answer),
            citations,
            evidence,
        )
        return {
            "answer": _combined_answer(retrieval_results, result.answer),
            "expanded_answer": result.answer,
            "retrieval_results": retrieval_results,
            "mode": "strict",
            "generated_by": "llm",
            "model": result.model,
            "citations": valid_citations,
            "warning": embedding_warning,
        }
    except LlmUnavailable as exc:
        expanded_answer = normalize_answer_text(_extractive_answer(evidence))
        return {
            "answer": _combined_answer(retrieval_results, expanded_answer),
            "expanded_answer": expanded_answer,
            "retrieval_results": retrieval_results,
            "mode": "strict",
            "generated_by": "local_extractive_fallback",
            "model": None,
            "citations": citations,
            "warning": "；".join(
                value
                for value in (
                    embedding_warning,
                    f"模型调用失败，已降级为本地检索：{exc}",
                )
                if value
            ),
        }
