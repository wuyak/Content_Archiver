# -*- coding: utf-8 -*-
"""
登录状态与浏览器会话服务。
"""

from __future__ import annotations

import asyncio

from browser import BrowserManager, DATA_DIR
from login import is_logged_in, wait_for_manual_login

DEFAULT_LOGIN_ENTRY_URL = "https://www.zhihu.com"


async def get_login_status(entry_url: str = DEFAULT_LOGIN_ENTRY_URL, headless: bool = False) -> dict:
    async with BrowserManager(headless=headless) as browser:
        await browser.page.goto(entry_url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2)
        logged_in = await is_logged_in(browser.page)
        return {
            "ok": True,
            "logged_in": logged_in,
            "login_dir": str(DATA_DIR.resolve()),
            "entry_url": entry_url,
            "message": "Login state is available" if logged_in else "Login required",
        }


async def ensure_login_session(
    entry_url: str = DEFAULT_LOGIN_ENTRY_URL,
    timeout_sec: int = 120,
    headless: bool = False,
) -> dict:
    async with BrowserManager(headless=headless) as browser:
        await browser.page.goto(entry_url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(2)
        already_logged_in = await is_logged_in(browser.page)
        login_performed = False
        if not already_logged_in:
            await wait_for_manual_login(browser.page, timeout=timeout_sec)
            login_performed = True

        return {
            "ok": True,
            "logged_in": True,
            "login_performed": login_performed,
            "login_dir": str(DATA_DIR.resolve()),
            "entry_url": entry_url,
            "message": "Login completed" if login_performed else "Login state is already available",
        }


async def ensure_login_ready(
    entry_url: str = DEFAULT_LOGIN_ENTRY_URL,
    timeout_sec: int = 120,
    headless: bool = False,
) -> dict:
    """
    确保本地登录态可用。

    这个函数会先单独检查登录态；
    如果未登录，就开启一个独立登录流程完成登录并落盘到 `.browser_data/`。
    后续抓取应重新开启新的浏览器上下文，避免用户手动关闭登录窗口后当前 page/context 失效。
    """
    status = await get_login_status(entry_url=entry_url, headless=headless)
    if status.get("logged_in"):
        return {
            **status,
            "login_performed": False,
        }

    login_result = await ensure_login_session(
        entry_url=entry_url,
        timeout_sec=timeout_sec,
        headless=False,
    )
    return login_result
