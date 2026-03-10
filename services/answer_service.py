# -*- coding: utf-8 -*-
"""
知乎回答抓取服务。
"""

from __future__ import annotations

from typing import Any, Dict

from answer import fetch_answer, process_answer


async def get_answer_bundle(page, url: str, include_markdown: bool = False, include_images: bool = True) -> Dict[str, Any]:
    data = await fetch_answer(page, url)
    markdown = None
    images = []
    if include_markdown or include_images:
        result = process_answer(data, url)
        if include_markdown:
            markdown = result.markdown
        if include_images:
            images = [{"url": image_url, "filename": filename} for image_url, filename in result.images]

    return {
        "kind": data.get("kind", "answer"),
        "title": data.get("title", ""),
        "author": data.get("author", ""),
        "author_url": data.get("author_url", ""),
        "voteup_count": data.get("voteup_count", "0"),
        "comment_count": data.get("comment_count", 0),
        "created_time": data.get("created_time", ""),
        "edit_time": data.get("edit_time", ""),
        "ip_location": data.get("ip_location", ""),
        "content_html": data.get("content_html", ""),
        "content_md": data.get("content_md", ""),
        "markdown": markdown,
        "images": images,
        "page_url": data.get("page_url", ""),
        "requested_url": data.get("requested_url", url),
        "blocked": bool(data.get("blocked", False)),
        "block_reason": data.get("block_reason", ""),
    }
