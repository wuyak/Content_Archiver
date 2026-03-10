# -*- coding: utf-8 -*-
"""
知乎归档主编排服务。
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from answer import process_answer
from browser import BrowserManager
from comment import generate_markdown
from services.answer_service import get_answer_bundle
from services.comment_service import get_comment_bundle
from services.session_service import DEFAULT_LOGIN_ENTRY_URL, ensure_login_ready, get_login_status
from services.storage_service import (
    build_artifact,
    build_manifest,
    build_output_dir,
    download_images,
    write_json_file,
    write_text_file,
)
from services.url_service import parse_zhihu_url


VALID_MODES = {"answer", "comments", "all"}
VALID_ORDERS = {"default", "latest", "both"}
VALID_RETURN_MODES = {"summary", "preview", "inline"}


def _answer_excerpt(text: str, limit: int) -> str:
    if not text:
        return ""
    return text[:limit].strip()


def _answer_is_blocked(answer_bundle: Optional[Dict[str, Any]]) -> bool:
    if not answer_bundle:
        return False
    if answer_bundle.get("blocked"):
        return True
    return not answer_bundle.get("title") and not answer_bundle.get("content_md") and bool(answer_bundle.get("page_url"))


async def run_archive(
    *,
    url: str,
    mode: str = "all",
    order: str = "both",
    output_dir: str = "./output",
    include_images: bool = True,
    headless: bool = False,
    return_mode: str = "summary",
    inline_preview_chars: int = 300,
    auto_login: bool = True,
    login_entry_url: str = DEFAULT_LOGIN_ENTRY_URL,
    probe_first: bool = True,
    probe_timeout_sec: float = 3.0,
    takeover_on_blocked: bool = False,
    takeover_timeout_sec: int = 180,
    browser_channel: str | None = None,
) -> dict[str, Any]:
    parsed = parse_zhihu_url(url)
    if not parsed:
        return {
            "ok": False,
            "status": "failed",
            "message": "非法知乎链接",
            "errors": [f"Invalid Zhihu URL: {url}"],
            "warnings": [],
        }

    if mode not in VALID_MODES:
        return {
            "ok": False,
            "status": "failed",
            "message": "非法 mode 参数",
            "errors": [f"Unsupported mode: {mode}"],
            "warnings": [],
        }

    if order not in VALID_ORDERS:
        return {
            "ok": False,
            "status": "failed",
            "message": "非法 order 参数",
            "errors": [f"Unsupported order: {order}"],
            "warnings": [],
        }

    if return_mode not in VALID_RETURN_MODES:
        return {
            "ok": False,
            "status": "failed",
            "message": "非法 return_mode 参数",
            "errors": [f"Unsupported return_mode: {return_mode}"],
            "warnings": [],
        }

    started_at = time.time()
    files: List[str] = []
    artifacts: List[Dict[str, str]] = []
    warnings: List[str] = []
    answer_bundle: Optional[Dict[str, Any]] = None
    comment_bundle: Optional[Dict[str, Any]] = None
    answer_result = None
    image_stats = {"downloaded": 0, "total": 0, "files": []}

    if auto_login:
        # 登录态检查用“可见窗口”的上下文更可靠；避免 headless 下误判未登录。
        await ensure_login_ready(entry_url=login_entry_url, headless=False)
    else:
        login_status = await get_login_status(entry_url=login_entry_url, headless=False)
        if not login_status.get("logged_in"):
            return {
                "ok": False,
                "status": "needs_login",
                "message": "当前知乎登录态不可用，请先单独完成登录，再执行抓取",
                "warnings": [login_status.get("message", "Login required")],
                "errors": [],
            }

    if probe_first:
        from services.probe_service import probe_target, takeover_verify_target

        probe = await probe_target(
            url=url,
            headless=headless,
            channel=browser_channel,
            timeout_sec=probe_timeout_sec,
        )
        if probe.get("ok") and probe.get("blocked") and takeover_on_blocked:
            warnings.append("probe 发现拦截，将启动人工接管以完成验证")
            await takeover_verify_target(url=url, channel=browser_channel, timeout_sec=takeover_timeout_sec)
            probe = await probe_target(
                url=url,
                headless=False,
                channel=browser_channel,
                timeout_sec=probe_timeout_sec,
            )

        if probe.get("ok") and probe.get("blocked"):
            message = "probe 发现目标页触发安全验证/拦截，已快速返回"
            warnings.append(message)
            errors = []
            if probe.get("page_url"):
                errors.append(f"blocked_url={probe.get('page_url')}")
            if probe.get("block_reason"):
                errors.append(f"block_reason={probe.get('block_reason')}")
            return {
                "ok": False,
                "status": "blocked",
                "target": parsed,
                "title": probe.get("title", ""),
                "author": probe.get("author", ""),
                "output_dir": None,
                "folder_name": None,
                "manifest_path": None,
                "primary_output": None,
                "artifacts": [],
                "files": [],
                "stats": {
                    "total_seconds": round(time.time() - started_at, 2),
                },
                "message": message,
                "warnings": warnings,
                "errors": errors,
            }

    async with BrowserManager(headless=headless, channel=browser_channel) as browser:
        answer_bundle = await get_answer_bundle(
            browser.page,
            url,
            include_markdown=False,
            include_images=include_images and mode in ("answer", "all"),
        )

    if _answer_is_blocked(answer_bundle):
        if takeover_on_blocked:
            from services.probe_service import takeover_verify_target

            warnings.append("目标页触发安全验证，将打开普通浏览器等待你完成验证")
            await takeover_verify_target(url=url, channel=browser_channel, timeout_sec=takeover_timeout_sec)
            warnings.append("验证结束，将重新尝试抓取")
            async with BrowserManager(headless=False, channel=browser_channel) as browser:
                answer_bundle = await get_answer_bundle(
                    browser.page,
                    url,
                    include_markdown=False,
                    include_images=include_images and mode in ("answer", "all"),
                )

        if _answer_is_blocked(answer_bundle):
            blocked_url = answer_bundle.get("page_url", "")
            block_reason = answer_bundle.get("block_reason", "zhihu_access_blocked")
            message = "知乎返回了安全验证或登录拦截页，当前无法直接抓取正文"
            warnings.append(message)
            return {
                "ok": False,
                "status": "blocked",
                "target": parsed,
                "title": "",
                "author": answer_bundle.get("author", ""),
                "output_dir": None,
                "folder_name": None,
                "manifest_path": None,
                "primary_output": None,
                "artifacts": [],
                "files": [],
                "stats": {
                    "total_seconds": round(time.time() - started_at, 2),
                },
                "message": message,
                "warnings": warnings,
                "errors": [f"blocked_url={blocked_url}", f"block_reason={block_reason}"],
            }

    resolved_output_dir, folder_name = build_output_dir(
        output_dir,
        answer_bundle.get("author", "anonymous"),
        answer_bundle.get("title", "untitled"),
    )

    if mode in ("answer", "all"):
        answer_result = process_answer(answer_bundle, url)
        if include_images and answer_result.images:
            async with BrowserManager(headless=headless, channel=browser_channel) as browser:
                image_stats = await download_images(browser, answer_result.images, f"{resolved_output_dir}/images")
        answer_path = write_text_file(f"{resolved_output_dir}/answer.md", answer_result.markdown)
        files.append(answer_path)
        artifacts.append(build_artifact("answer_markdown", answer_path, "知乎回答正文 Markdown"))

        answer_json_payload = {
            "target": parsed,
            "kind": answer_bundle.get("kind", parsed.get("kind", "answer")),
            "title": answer_bundle.get("title", ""),
            "author": answer_bundle.get("author", ""),
            "author_url": answer_bundle.get("author_url", ""),
            "voteup_count": answer_bundle.get("voteup_count", "0"),
            "comment_count": answer_bundle.get("comment_count", 0),
            "created_time": answer_bundle.get("created_time", ""),
            "edit_time": answer_bundle.get("edit_time", ""),
            "ip_location": answer_bundle.get("ip_location", ""),
            "content_md": answer_bundle.get("content_md", ""),
            "content_html": answer_bundle.get("content_html", ""),
            "images": answer_bundle.get("images", []),
            "local_image_files": image_stats["files"],
        }
        answer_json_path = write_json_file(f"{resolved_output_dir}/answer.json", answer_json_payload)
        files.append(answer_json_path)
        artifacts.append(build_artifact("answer_json", answer_json_path, "知乎回答结构化 JSON"))
        if answer_bundle.get("kind") == "article":
            artifacts[-1]["description"] = "知乎专栏结构化 JSON"
            artifacts[-2]["description"] = "知乎专栏正文 Markdown"

    if mode in ("comments", "all"):
        async with BrowserManager(headless=headless, channel=browser_channel) as browser:
            comment_bundle = await get_comment_bundle(
                browser,
                url,
                order=order,
                include_markdown=False,
                include_data=True,
            )

            if order in ("both", "default"):
                default_markdown = generate_markdown(comment_bundle["default_objects"], url)
                default_comment_path = write_text_file(
                    f"{resolved_output_dir}/default_comment.md",
                    default_markdown,
                )
                files.append(default_comment_path)
                artifacts.append(build_artifact("default_comment_markdown", default_comment_path, "默认排序评论 Markdown"))

                default_comment_json_path = write_json_file(
                    f"{resolved_output_dir}/default_comment.json",
                    {
                        "target": parsed,
                        "order": "default",
                        "stats": comment_bundle["stats"],
                        "comments": comment_bundle["default_comments"],
                    },
                )
                files.append(default_comment_json_path)
                artifacts.append(build_artifact("default_comment_json", default_comment_json_path, "默认排序评论结构化 JSON"))

            if order in ("both", "latest"):
                latest_markdown = generate_markdown(comment_bundle["latest_objects"], url)
                latest_comment_path = write_text_file(
                    f"{resolved_output_dir}/latest_comment.md",
                    latest_markdown,
                )
                files.append(latest_comment_path)
                artifacts.append(build_artifact("latest_comment_markdown", latest_comment_path, "最新排序评论 Markdown"))

                latest_comment_json_path = write_json_file(
                    f"{resolved_output_dir}/latest_comment.json",
                    {
                        "target": parsed,
                        "order": "latest",
                        "stats": comment_bundle["stats"],
                        "comments": comment_bundle["latest_comments"],
                    },
                )
                files.append(latest_comment_json_path)
                artifacts.append(build_artifact("latest_comment_json", latest_comment_json_path, "最新排序评论结构化 JSON"))

    stats = {
        "images_downloaded": image_stats["downloaded"],
        "images_total": image_stats["total"],
        "total_seconds": round(time.time() - started_at, 2),
    }
    if comment_bundle:
        stats.update(comment_bundle["stats"])

    manifest = build_manifest(
        target=parsed,
        mode=mode,
        order=order,
        output_dir=resolved_output_dir,
        title=answer_bundle.get("title", ""),
        author=answer_bundle.get("author", ""),
        artifacts=artifacts,
        stats=stats,
        warnings=warnings,
    )
    manifest_path = write_json_file(f"{resolved_output_dir}/manifest.json", manifest)
    files.append(manifest_path)
    artifacts.append(build_artifact("manifest", manifest_path, "归档结果说明清单"))
    manifest["artifacts"] = artifacts
    manifest["files"] = [artifact["path"] for artifact in artifacts]
    manifest["primary_output"] = manifest_path
    write_json_file(manifest_path, manifest)

    result = {
        "ok": True,
        "status": "completed",
        "target": parsed,
        "title": answer_bundle.get("title", ""),
        "author": answer_bundle.get("author", ""),
        "output_dir": resolved_output_dir,
        "folder_name": folder_name,
        "manifest_path": manifest_path,
        "primary_output": manifest_path,
        "artifacts": artifacts,
        "files": files,
        "stats": stats,
        "warnings": warnings,
        "errors": [],
    }

    if return_mode in ("preview", "inline"):
        result["preview"] = {
            "kind": answer_bundle.get("kind", parsed.get("kind", "answer")),
            "title": answer_bundle.get("title", ""),
            "author": answer_bundle.get("author", ""),
            "answer_excerpt": _answer_excerpt(answer_bundle.get("content_md", ""), inline_preview_chars),
            "read_hint": "先读 manifest.json，再按需读 answer.json / default_comment.json / latest_comment.json。",
        }

    if return_mode == "inline":
        result["answer_markdown"] = answer_result.markdown if answer_result is not None else None
        if comment_bundle:
            result["default_comment_markdown"] = (
                generate_markdown(comment_bundle["default_objects"], url) if order in ("both", "default") else None
            )
            result["latest_comment_markdown"] = (
                generate_markdown(comment_bundle["latest_objects"], url) if order in ("both", "latest") else None
            )

    return result
