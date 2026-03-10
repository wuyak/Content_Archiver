# -*- coding: utf-8 -*-
"""
知乎评论抓取服务。
"""

from __future__ import annotations

from typing import Any, Dict

from comment import fetch_comments, generate_markdown


def comment_to_dict(comment) -> Dict[str, Any]:
    return {
        "id": comment.id,
        "author": comment.author,
        "author_id": comment.author_id,
        "author_url": comment.author_url,
        "content": comment.content,
        "vote_count": comment.vote_count,
        "created_time": comment.created_time,
        "child_count": comment.child_count,
        "parent_id": comment.parent_id,
        "reply_to_author": comment.reply_to_author,
        "reply_to_url": comment.reply_to_url,
        "ip_location": comment.ip_location,
        "children": [comment_to_dict(child) for child in comment.children],
    }


async def get_comment_bundle(
    browser,
    url: str,
    order: str = "both",
    include_markdown: bool = False,
    include_data: bool = False,
) -> Dict[str, Any]:
    default_comments, latest_comments, stats = await fetch_comments(browser, url)
    api_error = getattr(browser, "last_api_error", None)

    default_markdown = None
    latest_markdown = None
    if include_markdown:
        if order in ("both", "default"):
            default_markdown = generate_markdown(default_comments, url)
        if order in ("both", "latest"):
            latest_markdown = generate_markdown(latest_comments, url)

    return {
        "order": order,
        "stats": stats,
        "api_error": api_error,
        "default_comments": [comment_to_dict(comment) for comment in default_comments] if include_data else None,
        "latest_comments": [comment_to_dict(comment) for comment in latest_comments] if include_data else None,
        "default_markdown": default_markdown,
        "latest_markdown": latest_markdown,
        "default_objects": default_comments,
        "latest_objects": latest_comments,
    }
