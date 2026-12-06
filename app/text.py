from __future__ import annotations

import re


TOKEN_PATTERN = re.compile(r"[a-zA-Z0-9_]+|[\u3400-\u4dbf\u4e00-\u9fff]+")


def tokenize(text: str) -> list[str]:
    tokens: list[str] = []
    for match in TOKEN_PATTERN.findall(text.lower()):
        if match.isascii():
            if len(match) >= 2 or match.isdigit():
                tokens.append(match)
            continue
        if len(match) == 1:
            tokens.append(match)
            continue
        tokens.extend(match[index : index + 2] for index in range(len(match) - 1))
        if len(match) <= 6:
            tokens.append(match)
    return tokens

