# -*- coding: utf-8 -*-
"""
Zhihu Archive MCP Server.

运行方式:
    python -m mcp_server.server
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

try:
    from mcp.server.fastmcp import FastMCP
except ModuleNotFoundError as exc:
    if exc.name in {"mcp", "mcp.server", "mcp.server.fastmcp"}:
        raise SystemExit(
            '缺少依赖: 请先使用 Python 3.10+ 环境，并执行 `pip install -e .` '
            '或 `pip install "mcp[cli]"`'
        ) from exc
    raise

from services.archive_service import run_archive
from services.answer_service import get_answer_bundle
from services.comment_service import get_comment_bundle
from services.session_service import ensure_login_ready, ensure_login_session, get_login_status
from services.url_service import is_valid_zhihu_url

from browser import BrowserManager
from mcp_server.schemas import CodexSummary, ExportResult, LoginStatusResult


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = str((PROJECT_ROOT / "output").resolve())


mcp = FastMCP("zhihu-archive", json_response=True)


def _build_login_summary(tool: str, logged_in: bool, message: str, login_dir: str) -> CodexSummary:
    return CodexSummary(
        tool=tool,
        status="ready" if logged_in else "needs_login",
        headline="知乎登录态可用" if logged_in else "需要先完成知乎登录",
        needs_user_action=not logged_in,
        next_action="可以直接调用 zhihu_archive_run" if logged_in else "调用 zhihu_archive_login 完成登录",
        output_dir=login_dir,
        warnings=[] if logged_in else [message],
    )


def _build_export_summary(result: dict) -> CodexSummary:
    ok = result.get("ok", False)
    files = result.get("files", [])
    warnings = result.get("warnings", [])
    if not ok:
        return CodexSummary(
            tool="zhihu_archive_run",
            status="failed",
            headline=result.get("message") or "知乎归档失败",
            needs_user_action=True,
            next_action="检查 URL、登录态和错误信息",
            primary_output=result.get("manifest_path"),
            output_files=files,
            warnings=warnings + result.get("errors", []),
        )

    return CodexSummary(
        tool="zhihu_archive_run",
        status="completed",
        headline="知乎内容已全量导出，先读 manifest.json",
        needs_user_action=False,
        next_action="先读取 manifest.json，再按需读 answer.json / 评论 JSON / Markdown",
        output_dir=result.get("output_dir"),
        primary_output=result.get("manifest_path"),
        output_files=files,
        warnings=warnings,
    )


@mcp.tool()
async def zhihu_archive_validate_url(url: str) -> dict:
    """检查输入是不是合法的知乎回答或知乎专栏链接。"""
    valid = is_valid_zhihu_url(url)
    return {
        "ok": True,
        "valid": valid,
        "url": url,
        "message": "合法知乎链接" if valid else "不是合法的知乎链接",
    }


@mcp.tool()
async def zhihu_archive_login_status(
    entry_url: str = "https://www.zhihu.com",
    headless: bool = False,
) -> dict:
    """检查当前本地登录态是否可用。"""
    result = await get_login_status(entry_url=entry_url, headless=headless)
    return LoginStatusResult(
        **result,
        codex_summary=_build_login_summary(
            tool="zhihu_archive_login_status",
            logged_in=result["logged_in"],
            message=result["message"],
            login_dir=result["login_dir"],
        ).to_dict(),
        warnings=[],
        errors=[],
    ).to_dict()


@mcp.tool()
async def zhihu_archive_login(
    entry_url: str = "https://www.zhihu.com",
    timeout_sec: int = 120,
    headless: bool = False,
) -> dict:
    """打开浏览器并等待人工完成知乎登录。"""
    result = await ensure_login_session(
        entry_url=entry_url,
        timeout_sec=timeout_sec,
        headless=headless,
    )
    return LoginStatusResult(
        **result,
        codex_summary=CodexSummary(
            tool="zhihu_archive_login",
            status="ready",
            headline="知乎登录完成",
            needs_user_action=False,
            next_action="可以直接调用 zhihu_archive_run",
            output_dir=result["login_dir"],
            output_files=[],
            warnings=[],
        ).to_dict(),
        warnings=[],
        errors=[],
    ).to_dict()


@mcp.tool()
async def zhihu_archive_ensure_login(
    entry_url: str = "https://www.zhihu.com",
    timeout_sec: int = 120,
    headless: bool = False,
) -> dict:
    """确保本地知乎登录态可用；未登录时会引导登录，后续抓取可直接复用。"""
    result = await ensure_login_ready(
        entry_url=entry_url,
        timeout_sec=timeout_sec,
        headless=headless,
    )
    login_performed = result.get("login_performed", False)
    logged_in = result.get("logged_in", False)
    message = result.get("message", "")
    headline = "知乎登录态已就绪" if logged_in else "知乎登录态未就绪"
    next_action = "可以直接调用 zhihu_archive_run" if logged_in else "继续完成知乎登录"
    warnings = [] if logged_in else [message]
    return LoginStatusResult(
        ok=result.get("ok", True),
        logged_in=logged_in,
        login_dir=result["login_dir"],
        entry_url=result["entry_url"],
        message=message,
        codex_summary=CodexSummary(
            tool="zhihu_archive_ensure_login",
            status="ready" if logged_in else "needs_login",
            headline=headline,
            needs_user_action=not logged_in,
            next_action=next_action,
            output_dir=result["login_dir"],
            output_files=[],
            warnings=(["本次已新完成一次登录"] if login_performed and logged_in else warnings),
        ).to_dict(),
        warnings=(["本次已新完成一次登录"] if login_performed and logged_in else warnings),
        errors=[],
    ).to_dict()


@mcp.tool()
async def zhihu_archive_get_answer(
    url: str,
    include_markdown: bool = False,
    include_images: bool = True,
    headless: bool = False,
) -> dict:
    """抓取单个知乎正文和元信息。支持回答与专栏。"""
    if not is_valid_zhihu_url(url):
        return {
            "ok": False,
            "message": "非法知乎链接",
            "errors": [f"Invalid Zhihu URL: {url}"],
        }

    await ensure_login_ready(entry_url=url, headless=headless)

    async with BrowserManager(headless=headless) as browser:
        result = await get_answer_bundle(
            browser.page,
            url,
            include_markdown=include_markdown,
            include_images=include_images,
        )
        return {
            "ok": True,
            **result,
            "codex_summary": CodexSummary(
                tool="zhihu_archive_get_answer",
                status="completed",
                headline="知乎正文抓取完成",
                needs_user_action=False,
                next_action="如需评论可继续调用 zhihu_archive_get_comments 或 zhihu_archive_run",
                warnings=[],
            ).to_dict(),
            "warnings": [],
            "errors": [],
        }


@mcp.tool()
async def zhihu_archive_get_comments(
    url: str,
    order: Literal["default", "latest", "both"] = "both",
    include_markdown: bool = False,
    include_data: bool = False,
    headless: bool = False,
) -> dict:
    """抓取知乎评论。支持回答与专栏。"""
    if not is_valid_zhihu_url(url):
        return {
            "ok": False,
            "message": "非法知乎链接",
            "errors": [f"Invalid Zhihu URL: {url}"],
        }

    await ensure_login_ready(entry_url=url, headless=headless)

    async with BrowserManager(headless=headless) as browser:
        result = await get_comment_bundle(
            browser,
            url,
            order=order,
            include_markdown=include_markdown,
            include_data=include_data,
        )
        result.pop("default_objects", None)
        result.pop("latest_objects", None)
        return {
            "ok": True,
            **result,
            "codex_summary": CodexSummary(
                tool="zhihu_archive_get_comments",
                status="completed",
                headline="知乎评论抓取完成",
                needs_user_action=False,
                next_action="如需落盘导出可继续调用 zhihu_archive_run",
                warnings=[],
            ).to_dict(),
            "warnings": [],
            "errors": [],
        }


@mcp.tool()
async def zhihu_archive_run(
    url: str,
    mode: Literal["answer", "comments", "all"] = "all",
    order: Literal["default", "latest", "both"] = "both",
    output_dir: str = DEFAULT_OUTPUT_DIR,
    include_images: bool = True,
    headless: bool = False,
    return_mode: Literal["summary", "preview", "inline"] = "summary",
    inline_preview_chars: int = 300,
) -> dict:
    """主入口：全量归档知乎回答/专栏与评论，输出 md/json/manifest 文件，返回文件路径供 Codex 继续读取。"""
    result = await run_archive(
        url=url,
        mode=mode,
        order=order,
        output_dir=output_dir,
        include_images=include_images,
        headless=headless,
        return_mode=return_mode,
        inline_preview_chars=inline_preview_chars,
    )
    return ExportResult(
        **result,
        codex_summary=_build_export_summary(result).to_dict(),
    ).to_dict()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
