# -*- coding: utf-8 -*-
"""
数据模型
"""

from dataclasses import dataclass, field
from typing import List, Optional, Tuple


@dataclass
class AnswerResult:
    """正文处理结果"""
    markdown: str
    images: List[Tuple[str, str]] = field(default_factory=list)


@dataclass
class Comment:
    """评论"""
    id: str
    author: str
    author_id: str
    author_url: str
    content: str
    vote_count: int
    created_time: int
    child_count: int = 0
    parent_id: Optional[str] = None
    reply_to_author: Optional[str] = None
    reply_to_url: Optional[str] = None
    ip_location: Optional[str] = None
    children: List['Comment'] = field(default_factory=list)

    @classmethod
    def from_api(cls, data: dict, parent_id: str = None) -> 'Comment':
        author_data = data.get("author") or {}
        member = author_data.get("member") or author_data

        author_id = str(member.get("id") or member.get("uid") or "")
        url_token = (
            member.get("url_token") or member.get("slug") or
            member.get("user_token") or author_data.get("url_token") or
            author_data.get("slug") or ""
        )
        author_url = f"https://www.zhihu.com/people/{url_token}" if url_token else ""

        reply_to = data.get("reply_to_author") or {}
        reply_to_member = reply_to.get("member") or reply_to
        reply_to_name = reply_to_member.get("name") if reply_to_member else None
        reply_to_token = (
            reply_to_member.get("url_token") or reply_to_member.get("slug") or
            reply_to.get("url_token") or ""
        ) if reply_to_member else ""
        reply_to_url = f"https://www.zhihu.com/people/{reply_to_token}" if reply_to_token else ""

        child_count = data.get("child_comment_count", 0) or 0
        if child_count == 0:
            if data.get("child_comments"):
                child_count = len(data.get("child_comments", []))
            elif data.get("child_comment_next_offset"):
                child_count = 1

        ip_location = ""
        for tag in data.get("comment_tag", []):
            if tag.get("type") == "ip_info":
                ip_location = tag.get("text", "")
                break

        return cls(
            id=str(data.get("id", "")),
            author=member.get("name") or "匿名用户",
            author_id=author_id,
            author_url=author_url,
            content=data.get("content") or "",
            vote_count=data.get("like_count", 0) or data.get("vote_count", 0) or 0,
            created_time=data.get("created_time", 0),
            child_count=child_count,
            parent_id=parent_id,
            reply_to_author=reply_to_name,
            reply_to_url=reply_to_url,
            ip_location=ip_location,
            children=[]
        )
