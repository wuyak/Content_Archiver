# -*- coding: utf-8 -*-
"""
正文爬取。
支持知乎回答和知乎专栏文章。
"""

import asyncio
import re
from playwright.async_api import Page

from console import console_print
from models import AnswerResult
from utils import HtmlConverter, html_to_markdown


async def fetch_answer(page: Page, url: str) -> dict:
    """获取正文；根据页面类型自动兼容回答与专栏。"""
    if page.url != url:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3)

    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    await asyncio.sleep(2)

    data = await page.evaluate(r"""() => {
        const textOf = (el) => el ? (el.innerText || '').trim() : '';
        const firstHit = (selectors) => {
            for (const selector of selectors) {
                const hit = document.querySelector(selector);
                if (hit) return hit;
            }
            return null;
        };
        const hrefOf = (el) => {
            if (!el) return '';
            const href = el.getAttribute('href') || el.href || '';
            if (href.startsWith('//')) return `https:${href}`;
            return href;
        };
        const numOf = (text) => {
            const match = (text || '').match(/(\d+)/);
            return match ? parseInt(match[1], 10) : 0;
        };

        const result = {};
        const isArticle = location.hostname === 'zhuanlan.zhihu.com' || !!document.querySelector('h1.Post-Title');
        result.kind = isArticle ? 'article' : 'answer';

        const titleEl = firstHit(['h1.QuestionHeader-title', 'h1.Post-Title', 'article h1']);
        result.title = textOf(titleEl);

        const authorEl = firstHit([
            '.AuthorInfo-name .UserLink-link',
            'article a.UserLink-link[href*="/people/"]:not(:has(img))',
            'article a[href*="/people/"]:not(:has(img))',
            '.Post-Author .UserLink-link'
        ]);
        result.author = textOf(authorEl) || '匿名用户';
        result.author_url = hrefOf(authorEl);

        const voteEl = firstHit([
            '.VoteButton--up',
            'button[aria-label*="赞同"]',
            '.ContentItem-actions button:first-child',
            '.ContentItem-action.VoteButton',
            '.ContentItem-actions .VoteButton',
            'button[class*="VoteButton"]'
        ]);
        const voteText = textOf(voteEl);
        const voteMatch = voteText.match(/[\d.]+\s*[万亿]?/);
        result.voteup_count = voteMatch ? voteMatch[0].replace(/\s/g, '') : '0';

        const timeEl = firstHit(['.ContentItem-time', 'article .ContentItem-time', 'time']);
        const timeText = textOf(timeEl);
        const timeMatch = timeText.match(/(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2})/);
        const ipMatch = timeText.match(/・(.+)$/);
        result.edit_time = timeMatch ? timeMatch[1] : '';
        result.ip_location = ipMatch ? ipMatch[1].trim() : '';

        const metaPublished = document.querySelector('meta[itemprop="datePublished"]');
        const createdFallback = metaPublished ? (metaPublished.getAttribute('content') || '') : '';
        const tooltipSpan = timeEl ? timeEl.querySelector('[data-tooltip]') : null;
        result.created_time = (tooltipSpan ? tooltipSpan.getAttribute('data-tooltip') : '') || createdFallback;

        const commentButton = firstHit([
            '.ContentItem-actions button:nth-child(2)',
            '[class*="CommentButton"]',
            '.BottomActions-CommentBtn'
        ]);
        let commentCount = 0;
        if (commentButton) {
            const parentText = textOf(commentButton.parentElement);
            const ownText = textOf(commentButton);
            commentCount = numOf(parentText) || numOf(ownText);
        }
        result.comment_count = commentCount;

        const contentEl = firstHit([
            '.RichContent-inner',
            '.Post-RichText',
            'article .RichText.ztext',
            'article .RichText'
        ]);
        result.content_html = contentEl ? contentEl.innerHTML : '';
        return result;
    }""")

    if data.get("kind") == "article" and not data.get("created_time") and data.get("edit_time"):
        data["created_time"] = data["edit_time"]

    if data.get("kind") == "article" and not data.get("voteup_count"):
        title_text = data.get("title", "")
        vote_text = data.get("voteup_count", "")
        if title_text and not vote_text:
            data["voteup_count"] = "0"

    data["content_md"] = html_to_markdown(data.get("content_html", "")) if data.get("content_html") else ""
    kind_label = "专栏" if data.get("kind") == "article" else "回答"
    if data.get("kind") == "article" and data.get("created_time"):
        data["created_time"] = re.sub(r"T", " ", data["created_time"]).replace("+08:00", "")
    console_print(f"  {kind_label}正文: {data.get('title', 'N/A')[:40]}... (赞同 {data.get('voteup_count', 0)})")
    return data


def process_answer(data: dict, url: str) -> AnswerResult:
    """处理正文数据，返回 Markdown 和图片列表。"""
    converter = HtmlConverter(data.get("content_html", ""), extract_images=True)
    content_md = converter.convert()

    author = data.get('author', '匿名用户')
    author_url = data.get('author_url', '')
    author_display = f"[{author}]({author_url})" if author_url else author

    kind = data.get("kind", "answer")
    content_label = "知乎专栏" if kind == "article" else "知乎回答"
    meta = [f"**类型**: {content_label}", f"**作者**: {author_display}", f"**赞同**: {data.get('voteup_count', 0)}"]
    for key, label in [('comment_count', '评论数'), ('ip_location', 'IP属地'),
                       ('created_time', '发布于'), ('edit_time', '编辑于')]:
        if data.get(key):
            meta.append(f"**{label}**: {data[key]}")
    meta.append(f"**链接**: {url}")

    markdown = f"# {data.get('title', '知乎内容')}\n\n" + "\n".join(meta) + f"\n\n---\n\n{content_md}"
    return AnswerResult(markdown=markdown, images=converter.images)
