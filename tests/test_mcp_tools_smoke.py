# -*- coding: utf-8 -*-

import asyncio
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec("mcp") is not None, "mcp package not installed")
class McpSmokeTests(unittest.TestCase):
    def test_server_lists_expected_tools(self):
        from mcp import ClientSession
        from mcp.client.stdio import StdioServerParameters, stdio_client

        repo_root = Path(__file__).resolve().parent.parent
        expected_tools = {
            "zhihu_archive_validate_url",
            "zhihu_archive_login_status",
            "zhihu_archive_login",
            "zhihu_archive_ensure_login",
            "zhihu_archive_get_answer",
            "zhihu_archive_get_comments",
            "zhihu_archive_run",
        }

        async def runner():
            server = StdioServerParameters(
                command=sys.executable,
                args=["-m", "mcp_server.server"],
                cwd=str(repo_root),
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
            )
            async with stdio_client(server) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()

                    tools_result = await session.list_tools()
                    tool_names = {tool.name for tool in tools_result.tools}
                    self.assertTrue(expected_tools.issubset(tool_names))

                    call_result = await session.call_tool(
                        "zhihu_archive_validate_url",
                        {"url": "https://www.zhihu.com/question/123456/answer/987654"},
                    )
                    payload = call_result.model_dump(mode="python", by_alias=True)
                    structured = payload.get("structuredContent") or payload.get("structured_content")
                    if structured is None:
                        content = payload.get("content") or []
                        self.assertTrue(content)
                        structured = json.loads(content[0]["text"])
                    self.assertIsInstance(structured, dict)
                    self.assertTrue(structured.get("ok"))
                    self.assertTrue(structured.get("valid"))

                    article_result = await session.call_tool(
                        "zhihu_archive_validate_url",
                        {"url": "https://zhuanlan.zhihu.com/p/1990378803617371940"},
                    )
                    article_payload = article_result.model_dump(mode="python", by_alias=True)
                    article_structured = article_payload.get("structuredContent") or article_payload.get("structured_content")
                    if article_structured is None:
                        content = article_payload.get("content") or []
                        self.assertTrue(content)
                        article_structured = json.loads(content[0]["text"])
                    self.assertTrue(article_structured.get("valid"))

        asyncio.run(runner())


if __name__ == "__main__":
    unittest.main()
