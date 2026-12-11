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


async def _check_target_accessible(
    browser: BrowserManager,
    *,
    url: str,
) -> dict:
    """
    更稳的“可访问”判定：
    - 必须离开 /account/unhuman / signin / login 等拦截 URL
    - 必须出现正文容器且正文长度 > 0
    - 额外用一次 fetch_answer 侧的 bundle 判定（同一 context）
    """
    await browser.page.goto(url, wait_until="domcontentloaded", timeout=60000)
    await asyncio.sleep(1)

    snap = await browser.page.evaluate(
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
    normalized = (snap.get("url") or "").lower()
    blocked_by_url = any(keyword in normalized for keyword in ("/account/unhuman", "signin", "login"))
    content_len = int(snap.get("contentLen") or 0)

    if blocked_by_url:
        return {"ok": True, "accessible": False, "reason": "blocked_by_url", "snap": snap}
    if content_len <= 0:
        # 有时正文没渲染出来，但 API 已可用；再用 bundle 判定一次
        answer_bundle = await get_answer_bundle(
            browser.page,
            url,
            include_markdown=False,
            include_images=False,
        )
        blocked = _answer_is_blocked(answer_bundle)
        return {
            "ok": True,
            "accessible": not blocked,
            "reason": "bundle_probe",
            "snap": snap,
            "block_reason": answer_bundle.get("block_reason", ""),
            "page_url": answer_bundle.get("page_url", ""),
        }

    return {"ok": True, "accessible": True, "reason": "content_visible", "snap": snap}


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

            check = await _check_target_accessible(browser, url=url)
            last = check.get("snap")
            if check.get("accessible"):
                return {
                    "ok": True,
                    "status": "verified",
                    "message": "检测到目标页已恢复可访问（正文可见或探测已通过）",
                    "last": last,
                    "reason": check.get("reason", ""),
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
