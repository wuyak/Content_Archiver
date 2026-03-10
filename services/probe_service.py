# -*- coding: utf-8 -*-
"""
轻量探测：快速判断是否可抓取、是否需要人工介入验证。

注意：只做“识别/快速返回”，不做绕过。
"""

from __future__ import annotations

import asyncio
from typing import Any, Dict

from browser import BrowserManager
from login import is_logged_in
from services.answer_service import get_answer_bundle
from services.archive_service import _answer_is_blocked


async def takeover_verify_target(
    *,
    url: str,
    channel: str | None = None,
    timeout_sec: int = 180,
) -> dict:
    """
    打开可见浏览器，让用户手动完成知乎验证/登录拦截，然后返回“是否已恢复可访问”。

    只做人工接管，不做任何绕过。
    """

    async with BrowserManager(headless=False, channel=channel) as browser:
        await browser.page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(1)

        deadline = asyncio.get_event_loop().time() + timeout_sec
        last = None
        while True:
            remaining = deadline - asyncio.get_event_loop().time()
            if remaining <= 0:
                return {
                    "ok": False,
                    "status": "timeout",
                    "message": "等待人工完成验证超时",
                    "last": last,
                }

            # 轻量检测：不做滚动，只检查 URL 与页面提示文字/正文容器是否存在
            last = await browser.page.evaluate(
                r"""() => {
                    const url = location.href || '';
                    const bodyText = (document.body?.innerText || '').slice(0, 4000);
                    const contentEl = document.querySelector('.RichContent-inner')
                        || document.querySelector('.Post-RichText')
                        || document.querySelector('article .RichText.ztext')
                        || document.querySelector('article .RichText');
                    const contentLen = contentEl ? (contentEl.innerText || '').trim().length : 0;
                    const verificationText = /安全验证|验证码|请完成验证|验证后继续|异常访问|验证你不是机器人|请先登录后查看/.test(bodyText);
                    const loginButton = Array.from(document.querySelectorAll('button'))
                        .some((btn) => (btn.innerText || '').includes('登录'));
                    return { url, contentLen, verificationText, loginButton };
                }"""
            )

            normalized = (last.get("url") or "").lower()
            blocked_by_url = any(keyword in normalized for keyword in ("/account/unhuman", "signin", "login"))
            looks_like_gate = blocked_by_url or (
                bool(last.get("verificationText")) and int(last.get("contentLen") or 0) == 0
            )

            if not looks_like_gate:
                return {
                    "ok": True,
                    "status": "verified",
                    "message": "检测到目标页已恢复可访问（或已可见正文）",
                    "last": last,
                }

            await asyncio.sleep(2)


async def probe_target(
    *,
    url: str,
    headless: bool,
    channel: str | None = None,
    timeout_sec: float = 3.0,
) -> Dict[str, Any]:
    """
    在很短时间内探测：
    - 当前登录态是否可用
    - 目标页是否触发验证/拦截
    """

    async def runner() -> Dict[str, Any]:
        async with BrowserManager(headless=headless, channel=channel) as browser:
            await browser.page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(1)
            logged_in = await is_logged_in(browser.page)

            answer_bundle = await get_answer_bundle(
                browser.page,
                url,
                include_markdown=False,
                include_images=False,
            )
            blocked = _answer_is_blocked(answer_bundle)
            return {
                "ok": True,
                "logged_in": bool(logged_in),
                "blocked": bool(blocked),
                "block_reason": answer_bundle.get("block_reason", ""),
                "page_url": answer_bundle.get("page_url", ""),
                "title": answer_bundle.get("title", ""),
                "author": answer_bundle.get("author", ""),
                "api_error": browser.last_api_error,
            }

    try:
        return await asyncio.wait_for(runner(), timeout=timeout_sec)
    except asyncio.TimeoutError:
        return {
            "ok": False,
            "status": "timeout",
            "message": "probe 超时",
            "logged_in": None,
            "blocked": None,
            "api_error": None,
        }
