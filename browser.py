# -*- coding: utf-8 -*-
"""
浏览器管理模块

职责：Playwright 生命周期 + API 请求 + 限速 + 风控
不包含登录逻辑（登录在 login.py）
"""

import asyncio
import random
from typing import Optional
from pathlib import Path

from playwright.async_api import async_playwright, Page, BrowserContext, Playwright

from console import console_print


DATA_DIR = Path(__file__).parent / ".browser_data"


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
