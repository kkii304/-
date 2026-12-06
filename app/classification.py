from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .text import tokenize


CATEGORY_RULES = {
    "企业制度": ["制度", "规范", "政策", "报销", "差旅", "考勤", "审批"],
    "项目管理": ["项目", "计划", "里程碑", "迭代", "发布", "灰度", "负责人"],
    "学习资料": ["课程", "考试", "复习", "笔记", "论文", "学习", "讲义"],
    "技术资料": ["架构", "API", "数据库", "模型", "检索", "RAG", "代码", "向量"],
    "财务数据": ["预算", "财务", "成本", "收入", "支出", "发票"],
    "会议纪要": ["会议", "参会", "纪要", "决定", "负责"],
    "安全合规": ["权限", "安全", "加密", "租户", "审计", "隐私", "合规"],
    "产品说明": ["产品", "用户", "功能", "需求", "客户", "价格", "套餐"],
}

STOPWORDS = {
    "我们",
    "你们",
    "他们",
    "这个",
    "那个",
    "可以",
    "需要",
    "进行",
    "一个",
    "以及",
    "如果",
    "但是",
    "因为",
    "所以",
    "文件",
    "系统",
}


@dataclass
class DocumentClassification:
    category: str
    tags: list[str]
    summary: str
    topic_key: str


def normalize_topic_key(filename: str) -> str:
    stem = re.sub(r"\.[^.]+$", "", filename)
    stem = re.sub(r"(?:20\d{2}\s*年?)", "", stem)
    stem = re.sub(
        r"(?i)(?:[-_ ]?(?:v|ver|version)\d+(?:\.\d+)*|[-_ ]?(?:终版|最终版|定稿|副本|copy)|\(\d+\))$",
        "",
        stem,
    )
    stem = re.sub(r"[（(](?:终版|最终版|定稿|副本|copy)[）)]$", "", stem, flags=re.I)
    stem = re.sub(r"[\s_\-—·:：/\\（）()]+", "", stem)
    return stem.lower() or "未命名主题"


def _summary(text: str, limit: int = 240) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return ""
    sentences = re.split(r"(?<=[。！？.!?])\s*", cleaned)
    result = ""
    for sentence in sentences:
        if not sentence:
            continue
        if len(result) + len(sentence) > limit and result:
            break
        result += sentence
    return result[:limit].strip()


def classify_document(filename: str, text: str) -> DocumentClassification:
    sample = f"{filename}\n{text[:12_000]}"
    scores = {
        category: sum(sample.count(keyword) for keyword in keywords)
        for category, keywords in CATEGORY_RULES.items()
    }
    category = max(scores, key=scores.get) if scores and max(scores.values()) > 0 else "未分类"

    token_counts = Counter(
        token
        for token in tokenize(sample)
        if 2 <= len(token) <= 8
        and token not in STOPWORDS
        and not token.isdigit()
    )
    tags = [token for token, _ in token_counts.most_common(8)]
    if category != "未分类" and category not in tags:
        tags.insert(0, category)
    tags = list(dict.fromkeys(tags))[:8]
    return DocumentClassification(
        category=category,
        tags=tags,
        summary=_summary(text),
        topic_key=normalize_topic_key(filename),
    )


def detect_topic_conflicts(
    documents: list[dict[str, str]],
    *,
    limit: int = 12,
) -> list[dict[str, str]]:
    sentences: list[tuple[str, str, str]] = []
    for document in documents:
        for sentence in re.split(r"(?<=[。！？.!?])\s*", document["text"]):
            sentence = re.sub(r"\s+", " ", sentence).strip()
            values = re.findall(r"20\d{2}(?:年)?|\d+(?:\.\d+)?(?:%|元|天|小时|页|个)?", sentence)
            if sentence and values:
                sentences.append((document["name"], sentence, "|".join(sorted(set(values)))))

    conflicts: list[dict[str, str]] = []
    for index, (left_name, left_sentence, left_values) in enumerate(sentences):
        left_tokens = set(tokenize(left_sentence))
        for right_name, right_sentence, right_values in sentences[index + 1 :]:
            if left_name == right_name or left_values == right_values:
                continue
            right_tokens = set(tokenize(right_sentence))
            overlap = len(left_tokens & right_tokens)
            if overlap < 4:
                continue
            coverage = overlap / max(min(len(left_tokens), len(right_tokens)), 1)
            if coverage < 0.42:
                continue
            conflicts.append(
                {
                    "left_document": left_name,
                    "left_text": left_sentence[:300],
                    "right_document": right_name,
                    "right_text": right_sentence[:300],
                    "reason": "相同主题下的数字或日期不一致",
                }
            )
            if len(conflicts) >= limit:
                return conflicts
    return conflicts
