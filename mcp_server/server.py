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
from services.archive_service import _answer_is_blocked
from services.session_service import (
    DEFAULT_LOGIN_ENTRY_URL,
    ensure_login_ready,
    ensure_login_session,
    get_login_status,
)
from services.url_service import is_valid_zhihu_url
from services.probe_service import probe_target
from services.probe_service import takeover_verify_target

from browser import BrowserManager
from mcp_server.schemas import CodexSummary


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


def _build_login_result_payload(
    *,
    ok: bool,
    logged_in: bool,
    login_dir: str,
    entry_url: str,
    message: str,
    tool: str,
    status: str | None = None,
    headline: str | None = None,
    needs_user_action: bool | None = None,
    next_action: str | None = None,
    login_performed: bool = False,
    warnings: list[str] | None = None,
    errors: list[str] | None = None,
) -> dict:
    effective_status = status or ("ready" if logged_in else "needs_login")
    effective_headline = headline or ("知乎登录态可用" if logged_in else "需要先完成知乎登录")
    effective_needs_user_action = needs_user_action if needs_user_action is not None else (not logged_in)
    effective_next_action = next_action or (
        "可以直接调用 zhihu_archive_run" if logged_in else "调用 zhihu_archive_login 完成登录"
    )
    payload_warnings = warnings if warnings is not None else ([] if logged_in else [message])
    payload_errors = errors or []
    return {
        "ok": ok,
        "logged_in": logged_in,
        "login_dir": login_dir,
        "entry_url": entry_url,
        "message": message,
        "login_performed": login_performed,
        "codex_summary": CodexSummary(
            tool=tool,
            status=effective_status,
            headline=effective_headline,
            needs_user_action=effective_needs_user_action,
            next_action=effective_next_action,
            output_dir=login_dir,
            output_files=[],
            warnings=payload_warnings,
        ).to_dict(),
        "warnings": payload_warnings,
        "errors": payload_errors,
    }


async def _require_logged_in(tool: str, headless: bool) -> dict | None:
    status = await get_login_status(entry_url=DEFAULT_LOGIN_ENTRY_URL, headless=headless)
    if status.get("logged_in"):
        return None
    return _build_login_result_payload(
        ok=False,
        logged_in=False,
        login_dir=status["login_dir"],
        entry_url=status["entry_url"],
        message="当前知乎登录态不可用，请先单独完成登录，再执行抓取",
        tool=tool,
        status="needs_login",
        headline="需要先完成知乎登录",
        needs_user_action=True,
        next_action="先调用 zhihu_archive_login 或 zhihu_archive_ensure_login",
    )


def _build_export_summary(result: dict) -> CodexSummary:
    ok = result.get("ok", False)
    files = result.get("files", [])
    warnings = result.get("warnings", [])
    if not ok:
        status = result.get("status") or "failed"
        if status == "blocked":
            return CodexSummary(
                tool="zhihu_archive_run",
                status="blocked",
                headline=result.get("message") or "目标页触发了知乎安全验证",
                needs_user_action=True,
                next_action="在普通浏览器完成验证后重试（或开启人工接管模式）",
                primary_output=result.get("manifest_path"),
                output_files=files,
                warnings=warnings + result.get("errors", []),
            )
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
async def zhihu_archive_probe(
    url: str,
    headless: bool = False,
    timeout_sec: float = 3.0,
) -> dict:
    """轻量探测：快速判断是否需要人工介入验证。"""
    if not is_valid_zhihu_url(url):
        return {
            "ok": False,
            "message": "非法知乎链接",
            "errors": [f"Invalid Zhihu URL: {url}"],
        }
    result = await probe_target(url=url, headless=headless, timeout_sec=timeout_sec)
    blocked = bool(result.get("blocked"))
    status = "blocked" if blocked else "ready"
    headline = "probe：目标页触发安全验证" if blocked else "probe：目标页可抓取"
    next_action = "打开普通浏览器完成验证后重试" if blocked else "可继续调用 zhihu_archive_run"
    return {
        **result,
        "status": status,
        "codex_summary": CodexSummary(
            tool="zhihu_archive_probe",
            status=status,
            headline=headline,
            needs_user_action=blocked,
            next_action=next_action,
            warnings=([result.get("block_reason", "")] if blocked else []),
        ).to_dict(),
        "warnings": [],
        "errors": [],
    }


@mcp.tool()
async def zhihu_archive_login_status(
    entry_url: str = DEFAULT_LOGIN_ENTRY_URL,
    headless: bool = False,
) -> dict:
    """检查当前本地登录态是否可用。"""
    result = await get_login_status(entry_url=entry_url, headless=headless)
    return _build_login_result_payload(
        ok=result["ok"],
        logged_in=result["logged_in"],
        login_dir=result["login_dir"],
        entry_url=result["entry_url"],
        message=result["message"],
        tool="zhihu_archive_login_status",
    )


@mcp.tool()
async def zhihu_archive_login(
    entry_url: str = DEFAULT_LOGIN_ENTRY_URL,
    timeout_sec: int = 120,
    headless: bool = False,
) -> dict:
    """打开浏览器并等待人工完成知乎登录。"""
    result = await ensure_login_session(
        entry_url=entry_url,
        timeout_sec=timeout_sec,
        headless=headless,
    )
    return _build_login_result_payload(
        ok=result["ok"],
        logged_in=result["logged_in"],
        login_dir=result["login_dir"],
        entry_url=result["entry_url"],
        message=result["message"],
        tool="zhihu_archive_login",
        status="ready",
        headline="知乎登录完成",
        needs_user_action=False,
        next_action="可以直接调用 zhihu_archive_run",
        login_performed=result.get("login_performed", False),
        warnings=[],
    )


@mcp.tool()
async def zhihu_archive_ensure_login(
    entry_url: str = DEFAULT_LOGIN_ENTRY_URL,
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
    return _build_login_result_payload(
        ok=result.get("ok", True),
        logged_in=logged_in,
        login_dir=result["login_dir"],
        entry_url=result["entry_url"],
        message=message,
        tool="zhihu_archive_ensure_login",
        status="ready" if logged_in else "needs_login",
        headline=headline,
        needs_user_action=not logged_in,
        next_action=next_action,
        login_performed=login_performed,
        warnings=(["本次已新完成一次登录"] if login_performed and logged_in else warnings),
    )


@mcp.tool()
async def zhihu_archive_get_answer(
    url: str,
    include_markdown: bool = False,
    include_images: bool = True,
    headless: bool = False,
    takeover_on_blocked: bool = False,
    takeover_timeout_sec: int = 180,
) -> dict:
    """抓取单个知乎正文和元信息。支持回答与专栏。"""
    if not is_valid_zhihu_url(url):
        return {
            "ok": False,
            "message": "非法知乎链接",
            "errors": [f"Invalid Zhihu URL: {url}"],
        }

    login_required = await _require_logged_in("zhihu_archive_get_answer", headless=headless)
    if login_required:
        return login_required

    async with BrowserManager(headless=headless) as browser:
        result = await get_answer_bundle(
            browser.page,
            url,
            include_markdown=include_markdown,
            include_images=include_images,
        )
        if _answer_is_blocked(result):
            if takeover_on_blocked:
                await takeover_verify_target(url=url, timeout_sec=takeover_timeout_sec)
                async with BrowserManager(headless=False) as browser2:
                    result = await get_answer_bundle(
                        browser2.page,
                        url,
                        include_markdown=include_markdown,
                        include_images=include_images,
                    )
            if _answer_is_blocked(result):
                return {
                    "ok": False,
                    **result,
                    "status": "blocked",
                    "message": "知乎返回了安全验证或拦截页，当前自动抓取已停止",
                    "codex_summary": CodexSummary(
                        tool="zhihu_archive_get_answer",
                        status="blocked",
                        headline="目标页触发了知乎安全验证",
                        needs_user_action=True,
                        next_action="先在普通浏览器里完成验证，再重新调用本工具",
                        warnings=[result.get("block_reason", "zhihu_access_blocked")],
                    ).to_dict(),
                    "warnings": ["目标页已触发安全验证，已快速返回，未继续等待超时"],
                    "errors": [
                        f"block_reason={result.get('block_reason', '')}",
                        f"page_url={result.get('page_url', '')}",
                    ],
                }
            return {
                "ok": False,
                **result,
                "status": "blocked",
                "message": "知乎返回了安全验证或拦截页，当前自动抓取已停止",
                "codex_summary": CodexSummary(
                    tool="zhihu_archive_get_answer",
                    status="blocked",
                    headline="目标页触发了知乎安全验证",
                    needs_user_action=True,
                    next_action="先在普通浏览器里完成验证，再重新调用本工具",
                    warnings=[result.get("block_reason", "zhihu_access_blocked")],
                ).to_dict(),
                "warnings": ["目标页已触发安全验证，已快速返回，未继续等待超时"],
                "errors": [f"block_reason={result.get('block_reason', '')}", f"page_url={result.get('page_url', '')}"],
            }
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
    takeover_on_blocked: bool = False,
    takeover_timeout_sec: int = 180,
) -> dict:
    """抓取知乎评论。支持回答与专栏。"""
    if not is_valid_zhihu_url(url):
        return {
            "ok": False,
            "message": "非法知乎链接",
            "errors": [f"Invalid Zhihu URL: {url}"],
        }

    login_required = await _require_logged_in("zhihu_archive_get_comments", headless=headless)
    if login_required:
        return login_required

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
        api_error = result.get("api_error")
        if isinstance(api_error, dict) and api_error.get("code") in {40362, 40352, 10003}:
            if takeover_on_blocked:
                await takeover_verify_target(url=url, timeout_sec=takeover_timeout_sec)
                async with BrowserManager(headless=False) as browser2:
                    result = await get_comment_bundle(
                        browser2,
                        url,
                        order=order,
                        include_markdown=include_markdown,
                        include_data=include_data,
                    )
                    result.pop("default_objects", None)
                    result.pop("latest_objects", None)
                api_error = result.get("api_error")
                if not (isinstance(api_error, dict) and api_error.get("code") in {40362, 40352, 10003}):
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
            return {
                "ok": False,
                "status": "blocked",
                "message": "评论接口触发了风控/验证，建议先人工完成验证后再抓取",
                "api_error": api_error,
                "codex_summary": CodexSummary(
                    tool="zhihu_archive_get_comments",
                    status="blocked",
                    headline="评论接口触发了风控/验证",
                    needs_user_action=True,
                    next_action="先在普通浏览器完成验证，再重新调用本工具",
                    warnings=[api_error.get("message", "zhihu_comment_api_blocked")],
                ).to_dict(),
                "warnings": ["评论 API 返回异常，已快速返回，未继续等待超时"],
                "errors": [f"api_error={api_error}"],
            }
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
    takeover_on_blocked: bool = True,
    takeover_timeout_sec: int = 180,
    return_mode: Literal["summary", "preview", "inline"] = "summary",
    inline_preview_chars: int = 300,
) -> dict:
    """主入口：全量归档知乎回答/专栏与评论，输出 md/json/manifest 文件，返回文件路径供 Codex 继续读取。"""
    login_required = await _require_logged_in("zhihu_archive_run", headless=headless)
    if login_required:
        return {
            "ok": False,
            "status": "needs_login",
            "message": login_required["message"],
            "warnings": login_required["warnings"],
            "errors": login_required["errors"],
            "codex_summary": CodexSummary(
                tool="zhihu_archive_run",
                status="needs_login",
                headline="需要先完成知乎登录",
                needs_user_action=True,
                next_action="先调用 zhihu_archive_login 或 zhihu_archive_ensure_login",
                warnings=login_required["warnings"],
            ).to_dict(),
        }
    result = await run_archive(
        url=url,
        mode=mode,
        order=order,
        output_dir=output_dir,
        include_images=include_images,
        headless=headless,
        return_mode=return_mode,
        inline_preview_chars=inline_preview_chars,
        auto_login=False,
        login_entry_url=DEFAULT_LOGIN_ENTRY_URL,
        probe_first=True,
        takeover_on_blocked=takeover_on_blocked,
        takeover_timeout_sec=takeover_timeout_sec,
    )
    if not result.get("ok") and result.get("status") == "blocked":
        return {
            **result,
            "codex_summary": CodexSummary(
                tool="zhihu_archive_run",
                status="blocked",
                headline="目标页触发了知乎安全验证",
                needs_user_action=True,
                next_action="在普通浏览器完成验证后重试（或开启人工接管模式）",
                warnings=result.get("warnings", []) + result.get("errors", []),
            ).to_dict(),
        }
    return {**result, "codex_summary": _build_export_summary(result).to_dict()}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
