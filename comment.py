# -*- coding: utf-8 -*-
"""
评论爬取模块。
支持回答和专栏文章评论接口。
"""

import time
from typing import List, Set

from console import console_print
from models import Comment
from browser import BrowserManager
from services.url_service import parse_zhihu_url
from utils import html_to_text


# ==================== 内部工具函数 ====================

def _extract_target(url: str) -> tuple[str, str]:
    """从 URL 提取评论目标类型和 ID。"""
    parsed = parse_zhihu_url(url)
    if not parsed:
        raise ValueError(f"无法提取知乎内容 ID: {url}")

    if parsed["kind"] == "article":
        return "articles", parsed["article_id"]
    return "answers", parsed["answer_id"]


def _count_all(comments: List[Comment]) -> int:
    """计算评论总数（含嵌套）"""
    total = len(comments)
    for c in comments:
        total += _count_all(c.children)
    return total


# ==================== 核心爬取函数 ====================

async def _fetch_roots(
    browser: BrowserManager,
    target_kind: str,
    target_id: str,
    order_by: str
) -> List[Comment]:
    """
    爬取根评论列表（不含子评论）

    Args:
        order_by: "score"(默认排序) 或 "ts"(最新排序)
    """
    comments = []
    next_url = None

    while True:
        url = next_url or (
            f"https://www.zhihu.com/api/v4/comment_v5/{target_kind}/{target_id}/root_comment"
            f"?order_by={order_by}&limit=20&offset="
        )
        data = await browser.fetch_api(url)

        if data.get("error"):
            console_print(f"  API 错误: {data.get('error')}")
            break

        page_data = data.get("data", [])
        paging = data.get("paging", {})

        if not page_data:
            break

        for c in page_data:
            comments.append(Comment.from_api(c))

        if paging.get("is_end"):
            break

        next_url = paging.get("next")
        if not next_url:
            break

    return comments


async def _fetch_children_recursive(
    browser: BrowserManager,
    comment_id: str,
    visited: Set[str],
    depth: int = 0
) -> List[Comment]:
    """递归爬取子评论"""
    if depth >= 10:
        return []

    children = []
    offset = 0

    while True:
        url = f"https://www.zhihu.com/api/v4/comment_v5/comment/{comment_id}/child_comment?limit=20&offset={offset}"
        data = await browser.fetch_api(url)

        comments = data.get("data") or data.get("comments") or []
        paging = data.get("paging", {})

        if not comments:
            break

        for c in comments:
            child = Comment.from_api(c, parent_id=comment_id)
            if child.id and child.id not in visited:
                visited.add(child.id)
                children.append(child)
                if child.child_count > 0:
                    child.children = await _fetch_children_recursive(
                        browser, child.id, visited, depth + 1
                    )

        if paging.get("is_end") or len(comments) < 20:
            break

        offset += 20

    return children


async def _fill_children(browser: BrowserManager, comments: List[Comment]) -> int:
    """
    为根评论批量填充子评论

    Returns:
        子评论总数
    """
    with_children = [c for c in comments if c.child_count > 0]
    console_print(f"  需爬子评论: {len(with_children)}/{len(comments)} 条")

    total = 0
    for i, comment in enumerate(with_children, 1):
        t0 = time.time()
        visited = {comment.id}

        comment.children = await _fetch_children_recursive(
            browser, comment.id, visited
        )

        count = _count_all(comment.children)
        total += count
        elapsed = time.time() - t0
        author = comment.author.replace('\n', '').replace('\r', '')[:8]
        console_print(f"\x1b[2K\r    [{i}/{len(with_children)}] {author}: +{count} ({elapsed:.1f}s)", end="", flush=True)

    console_print()
    return total


def _reorder_by_ids(comments: List[Comment], ids: List[str]) -> List[Comment]:
    """按 ID 顺序重排评论列表"""
    lookup = {c.id: c for c in comments}
    return [lookup[cid] for cid in ids if cid in lookup]


# ==================== 对外接口 ====================

async def fetch_comments(
    browser: BrowserManager,
    answer_url: str
) -> tuple[List[Comment], List[Comment], dict]:
    """
    双排序爬取评论（子评论只爬一次）

    执行流程：
    1. 完整爬取「最新排序」（根+子）
    2. 仅爬取「默认排序」根评论 ID
    3. 用默认排序 ID 重排最新排序数据

    Returns:
        (default_comments, latest_comments, stats)
    """
    target_kind, target_id = _extract_target(answer_url)
    content_label = "专栏评论" if target_kind == "articles" else "回答评论"
    console_print(f"爬取{content_label}...")
    t_start = time.time()

    # 1. 爬最新排序（完整）
    console_print("\n[1/3] 最新排序...")
    t1 = time.time()
    latest = await _fetch_roots(browser, target_kind, target_id, "ts")
    root_time = time.time() - t1
    console_print(f"  根评论: {len(latest)} 条 ({root_time:.1f}s)")

    child_count = await _fill_children(browser, latest)
    child_time = time.time() - t1 - root_time
    console_print(f"  子评论: {child_count} 条 ({child_time:.1f}s)")

    # 2. 爬默认排序（仅根评论）
    console_print("\n[2/3] 默认排序...")
    t2 = time.time()
    default_roots = await _fetch_roots(browser, target_kind, target_id, "score")
    default_time = time.time() - t2
    console_print(f"  根评论: {len(default_roots)} 条 ({default_time:.1f}s)")

    # 3. 重排
    console_print("\n[3/3] 重排完成")
    default_ids = [c.id for c in default_roots]
    default = _reorder_by_ids(latest, default_ids)

    # 统计
    total_time = time.time() - t_start
    stats = {
        "latest_root": len(latest),
        "latest_child": child_count,
        "default_root": len(default),
        "total_time": total_time
    }
    console_print(f"\n总计: {len(latest) + child_count} 条 ({total_time:.1f}s)")

    return default, latest, stats


# ==================== Markdown 生成 ====================

def generate_markdown(comments: List[Comment], answer_url: str) -> str:
    """生成评论 Markdown。"""
    parsed = parse_zhihu_url(answer_url)
    target_label = "专栏链接" if parsed and parsed.get("kind") == "article" else "回答链接"

    def fmt_date(ts):
        try:
            return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "-"
        except:
            return "-"

    def fmt_author(name, url):
        return f"[{name}]({url})" if url else name

    def render_comment(c, depth=0):
        lines = []
        indent = ">" * depth + " " if depth else ""
        author = fmt_author(c.author, c.author_url)
        ip = f" · {c.ip_location}" if c.ip_location else ""

        if depth == 0:
            lines.append(f"## {render_comment.idx}. {author}")
            render_comment.idx += 1
            lines.append("")
            lines.append(f"> 赞同 {c.vote_count} | {fmt_date(c.created_time)}{ip}")
        else:
            reply = f" 回复 @{fmt_author(c.reply_to_author, c.reply_to_url)}" if c.reply_to_author else ""
            lines.append(f"{indent}**{author}**{reply} (赞同 {c.vote_count}) | {fmt_date(c.created_time)}{ip}")
            lines.append(indent)

        content = html_to_text(c.content)
        if content:
            for line in content.split('\n'):
                lines.append(f"{indent}{line}" if depth else line)
            lines.append(indent if depth else "")

        if c.children:
            if depth == 0:
                lines.extend(["", f"### 回复 ({len(c.children)} 条)", ""])
            for child in c.children:
                lines.extend(render_comment(child, depth + 1))

        if depth == 0:
            lines.extend(["---", ""])
        return lines

    render_comment.idx = 1
    total = _count_all(comments)
    header = ["# 评论区", "", f"**{target_label}**: {answer_url}", f"**评论总数**: {total} 条（主评论 {len(comments)} 条）", "", "---", ""]
    body = []
    for c in comments:
        body.extend(render_comment(c))
    return "\n".join(header + body)
