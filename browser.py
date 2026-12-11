# -*- coding: utf-8 -*-
"""
浏览器管理模块

职责：Playwright 生命周期 + API 请求 + 限速 + 风控
不包含登录逻辑（登录在 login.py）
"""

import asyncio
import random
import os
from typing import Optional
from pathlib import Path

from playwright.async_api import async_playwright, Page, BrowserContext, Playwright

from console import console_print


def _resolve_data_dir() -> Path:
    """
    Playwright 持久化用户数据目录（登录态/验证态落盘处）。

    - 默认放在项目目录下的 `.browser_data/`
    - 也可通过环境变量 `ZHIHU_ARCHIVE_DATA_DIR` 指定（支持 ~）
    """
    env = (os.environ.get("ZHIHU_ARCHIVE_DATA_DIR") or "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return (Path(__file__).parent / ".browser_data").resolve()


DATA_DIR = _resolve_data_dir()


class BrowserManager:
    """浏览器管理器"""

    def __init__(
        self,
        headless: bool = False,
        channel: str | None = None,
        delay: float = 0.15,
        jitter: float = 0.1,
        backoff: float = 30.0,
        max_retry: int = 3,
        fetch_timeout_ms: int = 15000,
    ):
        self.headless = headless
        self.channel = channel
        self.delay = delay
        self.jitter = jitter
        self.backoff = backoff
        self.max_retry = max_retry
        self.fetch_timeout_ms = fetch_timeout_ms

        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None
        self.page: Optional[Page] = None
        self.last_api_error: Optional[dict] = None

    async def __aenter__(self):
        DATA_DIR.mkdir(exist_ok=True)
        console_print(f"启动浏览器... (数据目录: {DATA_DIR})")

        self._playwright = await async_playwright().start()

        launch_kwargs = {"headless": self.headless}
        if self.channel:
            launch_kwargs["channel"] = self.channel
        self._context = await self._playwright.chromium.launch_persistent_context(str(DATA_DIR), **launch_kwargs)
        self.page = self._context.pages[0] if self._context.pages else await self._context.new_page()

        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self._context:
            await self._context.close()
        if self._playwright:
            await self._playwright.stop()
        console_print("浏览器已关闭")

    async def _rate_limit(self):
        wait = self.delay + random.uniform(0, self.jitter)
        await asyncio.sleep(wait)

    async def get_sanitized_storage_state(
        self,
        *,
        domain_like: str | None = "zhihu.com",
        include_origins: bool = False,
        max_cookies: int = 200,
        max_origin_keys: int = 200,
    ) -> dict:
        """
        导出一个“安全的会话快照”，用于判断登录态/验证态是否已落盘。

        注意：只返回 cookie 名称/域名等元信息，不返回 cookie 值或 localStorage 值。
        """
        if not self._context:
            return {"ok": False, "message": "Browser context not ready"}

        state = await self._context.storage_state()
        cookies = state.get("cookies") or []
        if domain_like:
            cookies = [c for c in cookies if domain_like in (c.get("domain") or "")]

        def _cookie_slim(c: dict) -> dict:
            return {
                "name": c.get("name", ""),
                "domain": c.get("domain", ""),
                "path": c.get("path", ""),
                "expires": c.get("expires", None),
                "httpOnly": bool(c.get("httpOnly", False)),
                "secure": bool(c.get("secure", False)),
                "sameSite": c.get("sameSite", ""),
            }

        cookie_slim = [_cookie_slim(c) for c in cookies[: max(0, int(max_cookies))]]

        origins_payload = None
        if include_origins:
            origins = state.get("origins") or []
            slim_origins = []
            for origin in origins:
                o = origin.get("origin", "")
                ls = origin.get("localStorage") or []
                keys = [i.get("name", "") for i in ls if isinstance(i, dict)]
                slim_origins.append(
                    {
                        "origin": o,
                        "localStorage_keys": keys[: max(0, int(max_origin_keys))],
                        "localStorage_count": len(keys),
                    }
                )
            origins_payload = slim_origins

        return {
            "ok": True,
            "user_data_dir": str(DATA_DIR),
            "cookie_domain_filter": domain_like,
            "cookie_count": len(cookies),
            "cookies": cookie_slim,
            "origins": origins_payload,
        }

    async def fetch_api(self, url: str, retry: int = 0) -> dict:
        """API 请求（带限速和风控检测）"""
        await self._rate_limit()

        js_code = f"""
        async () => {{
            const controller = new AbortController();
            const timer = setTimeout(() => controller.abort(), {self.fetch_timeout_ms});
            try {{
                const response = await fetch('{url}', {{
                    credentials: 'include',
                    signal: controller.signal,
                }});
                const text = await response.text();
                let json = {{}};
                try {{
                    json = JSON.parse(text || '{{}}');
                }} catch (_) {{
                    json = {{}};
                }}
                return response.ok ? json : {{ ...json, _http_status: response.status }};
            }} catch (e) {{
                return {{
                    error: {{
                        message: e.name === 'AbortError' ? 'fetch_timeout' : e.message
                    }},
                    data: []
                }};
            }} finally {{
                clearTimeout(timer);
            }}
        }}
        """
        result = await self.page.evaluate(js_code)

        error = result.get("error", {})
        if isinstance(error, dict) and error:
            self.last_api_error = error
        if isinstance(error, dict) and error.get("code") == 40362:
            if retry < self.max_retry:
                console_print(f"  [风控] 等待 {self.backoff}s 后重试 ({retry + 1}/{self.max_retry})")
                await asyncio.sleep(self.backoff)
                return await self.fetch_api(url, retry + 1)
            else:
                console_print("  [风控] 达到最大重试次数")
                return {"error": error, "data": []}

        if not error:
            self.last_api_error = None
        return result
