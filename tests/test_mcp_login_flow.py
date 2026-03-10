# -*- coding: utf-8 -*-

import importlib.util
import unittest
from unittest.mock import AsyncMock, patch


@unittest.skipUnless(importlib.util.find_spec("mcp") is not None, "mcp package not installed")
class McpLoginFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_get_answer_requires_login_without_triggering_manual_login(self):
        from mcp_server.server import zhihu_archive_get_answer

        with patch(
            "mcp_server.server.get_login_status",
            new=AsyncMock(
                return_value={
                    "ok": True,
                    "logged_in": False,
                    "login_dir": "/tmp/login",
                    "entry_url": "https://www.zhihu.com",
                    "message": "Login required",
                }
            ),
        ):
            result = await zhihu_archive_get_answer(
                url="https://www.zhihu.com/question/123456/answer/987654",
                include_markdown=False,
                include_images=False,
                headless=True,
            )

        self.assertFalse(result["ok"])
        self.assertEqual(result["codex_summary"]["status"], "needs_login")
        self.assertIn("先调用 zhihu_archive_login", result["codex_summary"]["next_action"])

    async def test_get_answer_returns_blocked_result_quickly(self):
        from mcp_server.server import zhihu_archive_get_answer

        class _FakeBrowserManager:
            def __init__(self, *args, **kwargs):
                self.page = object()

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc_val, exc_tb):
                return False

        blocked_bundle = {
            "kind": "answer",
            "title": "",
            "author": "匿名用户",
            "author_url": "",
            "voteup_count": "0",
            "comment_count": 0,
            "created_time": "",
            "edit_time": "",
            "ip_location": "",
            "content_html": "",
            "content_md": "",
            "markdown": None,
            "images": [],
            "page_url": "https://www.zhihu.com/account/unhuman?type=Q8J2L3",
            "requested_url": "https://www.zhihu.com/question/123456/answer/987654",
            "blocked": True,
            "block_reason": "zhihu_unhuman_or_login_gate",
        }

        with patch(
            "mcp_server.server.get_login_status",
            new=AsyncMock(
                return_value={
                    "ok": True,
                    "logged_in": True,
                    "login_dir": "/tmp/login",
                    "entry_url": "https://www.zhihu.com",
                    "message": "ok",
                }
            ),
        ), patch("mcp_server.server.BrowserManager", _FakeBrowserManager), patch(
            "mcp_server.server.get_answer_bundle",
            new=AsyncMock(return_value=blocked_bundle),
        ):
            result = await zhihu_archive_get_answer(
                url="https://www.zhihu.com/question/123456/answer/987654",
                include_markdown=False,
                include_images=False,
                headless=True,
            )

        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["codex_summary"]["status"], "blocked")

    async def test_run_archive_passes_auto_login_false(self):
        from mcp_server.server import zhihu_archive_run

        with patch(
            "mcp_server.server.get_login_status",
            new=AsyncMock(
                return_value={
                    "ok": True,
                    "logged_in": True,
                    "login_dir": "/tmp/login",
                    "entry_url": "https://www.zhihu.com",
                    "message": "ok",
                }
            ),
        ), patch(
            "mcp_server.server.run_archive",
            new=AsyncMock(
                return_value={
                    "ok": True,
                    "status": "completed",
                    "files": [],
                    "warnings": [],
                    "errors": [],
                    "output_dir": "/tmp/out",
                    "manifest_path": "/tmp/out/manifest.json",
                }
            ),
        ) as run_archive_mock:
            result = await zhihu_archive_run(
                url="https://www.zhihu.com/question/123456/answer/987654",
                mode="answer",
                order="default",
                headless=True,
            )

        self.assertTrue(result["ok"])
        self.assertFalse(run_archive_mock.await_args.kwargs["auto_login"])


if __name__ == "__main__":
    unittest.main()
