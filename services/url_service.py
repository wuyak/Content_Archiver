# -*- coding: utf-8 -*-
"""
知乎链接校验与解析。
支持：
- 回答链接：https://www.zhihu.com/question/<question_id>/answer/<answer_id>
- 专栏链接：https://zhuanlan.zhihu.com/p/<article_id>
"""

from __future__ import annotations

import re
from typing import Dict, Optional


ANSWER_URL_RE = re.compile(
    r"^https?://www\.zhihu\.com/question/(?P<question_id>\d+)/answer/(?P<answer_id>\d+)(?:[/?#].*)?$"
)
ARTICLE_URL_RE = re.compile(
    r"^https?://zhuanlan\.zhihu\.com/p/(?P<article_id>\d+)(?:[/?#].*)?$"
)


def parse_answer_url(url: str) -> Optional[Dict[str, str]]:
    if not url:
        return None
    match = ANSWER_URL_RE.match(url.strip())
    if not match:
        return None
    return {
        "url": url.strip(),
        "kind": "answer",
        "question_id": match.group("question_id"),
        "answer_id": match.group("answer_id"),
    }


def parse_article_url(url: str) -> Optional[Dict[str, str]]:
    if not url:
        return None
    match = ARTICLE_URL_RE.match(url.strip())
    if not match:
        return None
    return {
        "url": url.strip(),
        "kind": "article",
        "article_id": match.group("article_id"),
    }


def parse_zhihu_url(url: str) -> Optional[Dict[str, str]]:
    return parse_answer_url(url) or parse_article_url(url)


def is_valid_answer_url(url: str) -> bool:
    return parse_answer_url(url) is not None


def is_valid_article_url(url: str) -> bool:
    return parse_article_url(url) is not None


def is_valid_zhihu_url(url: str) -> bool:
    return parse_zhihu_url(url) is not None


def extract_answer_id(url: str) -> str:
    parsed = parse_answer_url(url)
    if not parsed:
        raise ValueError(f"非法知乎回答链接: {url}")
    return parsed["answer_id"]


def extract_article_id(url: str) -> str:
    parsed = parse_article_url(url)
    if not parsed:
        raise ValueError(f"非法知乎专栏链接: {url}")
    return parsed["article_id"]
