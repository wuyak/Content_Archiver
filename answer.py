# -*- coding: utf-8 -*-
"""
正文爬取
"""

import asyncio
from playwright.async_api import Page

from models import AnswerResult
from utils import HtmlConverter, html_to_markdown


async def fetch_answer(page: Page, url: str) -> dict:
    """获取回答正文"""
    if page.url != url:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3)

    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    await asyncio.sleep(2)

    data = await page.evaluate(r"""() => {
        const result = {};
        const titleEl = document.querySelector('h1.QuestionHeader-title');
        result.title = titleEl ? titleEl.innerText : '';

        const authorEl = document.querySelector('.AuthorInfo-name .UserLink-link');
        result.author = authorEl ? authorEl.innerText : '匿名用户';
        result.author_url = authorEl ? authorEl.href : '';

        const voteBtn = document.querySelector('.VoteButton--up')
            || document.querySelector('button[aria-label*="赞同"]')
            || document.querySelector('.ContentItem-actions button:first-child');
        const voteText = voteBtn ? voteBtn.innerText.trim() : '0';
        const voteMatch = voteText.match(/[\d.]+\s*[万亿]?/);
        result.voteup_count = voteMatch ? voteMatch[0].replace(/\s/g, '') : '0';

        const timeEl = document.querySelector('.ContentItem-time');
        const timeText = timeEl ? timeEl.innerText : '';
        const timeMatch = timeText.match(/(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})/);
        const ipMatch = timeText.match(/・(.+)$/);
        result.edit_time = timeMatch ? timeMatch[1] : '';
        result.ip_location = ipMatch ? ipMatch[1].trim() : '';

        const timeSpan = timeEl ? timeEl.querySelector('[data-tooltip]') : null;
        result.created_time = timeSpan ? timeSpan.getAttribute('data-tooltip') : '';

        const commentEl = document.querySelector('.ContentItem-actions button:nth-child(2), [class*="CommentButton"]');
        const commentText = commentEl ? commentEl.innerText : '';
        const commentMatch = commentText.match(/(\d+)/);
        result.comment_count = commentMatch ? parseInt(commentMatch[1]) : 0;

        const contentEl = document.querySelector('.RichContent-inner');
        result.content_html = contentEl ? contentEl.innerHTML : '';
        return result;
    }""")

    data["content_md"] = html_to_markdown(data.get("content_html", "")) if data.get("content_html") else ""
    print(f"  正文: {data.get('title', 'N/A')[:40]}... (赞同 {data.get('voteup_count', 0)})")
    return data


def process_answer(data: dict, url: str) -> AnswerResult:
    """处理正文数据，返回 Markdown 和图片列表"""
    converter = HtmlConverter(data.get("content_html", ""), extract_images=True)
    content_md = converter.convert()

    author = data.get('author', '匿名用户')
    author_url = data.get('author_url', '')
    author_display = f"[{author}]({author_url})" if author_url else author

    meta = [f"**作者**: {author_display}", f"**赞同**: {data.get('voteup_count', 0)}"]
    for key, label in [('comment_count', '评论数'), ('ip_location', 'IP属地'),
                       ('created_time', '发布于'), ('edit_time', '编辑于')]:
        if data.get(key):
            meta.append(f"**{label}**: {data[key]}")
    meta.append(f"**链接**: {url}")

    markdown = f"# {data.get('title', '知乎回答')}\n\n" + "\n".join(meta) + f"\n\n---\n\n{content_md}"
    return AnswerResult(markdown=markdown, images=converter.images)
