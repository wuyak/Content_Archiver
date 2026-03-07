# -*- coding: utf-8 -*-
"""
登录模块

职责：检测登录状态 + 等待手动登录
运行一次后登录状态保存在 .browser_data/
"""

import asyncio
from browser import BrowserManager
from console import console_print


async def is_logged_in(page) -> bool:
    """检测是否已登录（4层检测）"""
    if page is None:
        return False

    try:
        if page.is_closed():
            return False
    except Exception:
        return False

    # 1. URL 检测
    try:
        current_url = page.url or ""
    except Exception:
        return False

    if "signin" in current_url or "login" in current_url:
        return False

    # 2. 登录弹窗检测
    try:
        if await page.get_by_placeholder("密码").count() > 0:
            return False
    except Exception:
        return False

    # 3. 登录按钮检测
    try:
        if await page.get_by_role("button", name="登录/注册").count() > 0:
            return False
    except Exception:
        return False

    # 4. API 检测
    try:
        result = await page.evaluate("""
            () => fetch('https://www.zhihu.com/api/v4/me', { credentials: 'include' })
                .then(r => r.json()).catch(() => ({}))
        """)
        if not isinstance(result, dict):
            return False
        if result.get("error") or not result.get("id"):
            return False
    except Exception:
        return False

    return True


async def wait_for_manual_login(page, timeout: int = 120):
    """等待用户手动登录"""
    console_print("\n" + "=" * 50)
    console_print("  请在浏览器窗口中登录")
    console_print("  (扫码或密码登录均可)")
    console_print("=" * 50 + "\n")

    for i in range(timeout // 3):
        await asyncio.sleep(3)
        if await is_logged_in(page):
            console_print("[OK] 登录成功!")
            return True
        console_print(f"  等待中... ({(i+1)*3}s/{timeout}s)")

    raise TimeoutError("登录超时")


async def ensure_login(page, url: str):
    """确保已登录，未登录则等待手动登录"""
    console_print(f"打开页面: {url}")
    await page.goto(url, wait_until="domcontentloaded", timeout=60000)
    await asyncio.sleep(3)

    if not await is_logged_in(page):
        console_print("检测到需要登录")
        await wait_for_manual_login(page)
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3)


async def main():
    """交互式登录入口"""
    console_print("=" * 50)
    console_print("  知乎登录")
    console_print("=" * 50)
    console_print("\n浏览器窗口将打开，请手动登录。\n")

    async with BrowserManager(headless=False) as browser:
        await browser.page.goto("https://www.zhihu.com", wait_until="domcontentloaded")
        await asyncio.sleep(3)

        if await is_logged_in(browser.page):
            console_print("[OK] 已登录!")
        else:
            await wait_for_manual_login(browser.page)

    console_print("\n" + "=" * 50)
    console_print("  登录完成，现在可以运行 python run.py")
    console_print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
