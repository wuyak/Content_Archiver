# -*- coding: utf-8 -*-
"""
输出目录、文件写入与图片下载。
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

from console import console_print


def sanitize_filename(name: str, max_len: int = 50) -> str:
    name = re.sub(r'[<>:"/\\|?*]', "", name)
    name = re.sub(r"\s+", " ", name).strip()
    if len(name) > max_len:
        name = name[:max_len].rstrip()
    return name or "untitled"


def build_output_dir(base_dir: str, author: str, title: str) -> tuple[str, str]:
    output_base = Path(base_dir).expanduser().resolve()
    output_base.mkdir(parents=True, exist_ok=True)

    author_name = sanitize_filename(author or "anonymous", max_len=20)
    title_name = sanitize_filename(title or "untitled", max_len=40)
    folder_name = f"{author_name}_{title_name}"
    output_dir = output_base / folder_name
    output_dir.mkdir(parents=True, exist_ok=True)
    return str(output_dir), folder_name


def write_text_file(path: str, content: str) -> str:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(content, encoding="utf-8")
    return str(file_path.resolve())


def write_json_file(path: str, data: dict) -> str:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(file_path.resolve())


def build_artifact(kind: str, path: str, description: str = "") -> Dict[str, str]:
    artifact = {
        "kind": kind,
        "path": str(Path(path).resolve()),
    }
    if description:
        artifact["description"] = description
    return artifact


async def download_images(browser, image_urls: Sequence[Tuple[str, str]], images_dir: str) -> dict:
    if not image_urls:
        return {"downloaded": 0, "total": 0, "files": []}

    image_dir_path = Path(images_dir)
    image_dir_path.mkdir(parents=True, exist_ok=True)

    downloaded_files: List[str] = []
    success = 0
    for img_url, filename in image_urls:
        target = image_dir_path / filename
        try:
            response = await browser.page.request.get(img_url)
            if response.ok:
                img_data = await response.body()
                target.write_bytes(img_data)
                downloaded_files.append(str(target.resolve()))
                success += 1
            else:
                console_print(f"  [!] Image failed: {filename}")
        except Exception as exc:
            console_print(f"  [!] Image error: {filename} ({exc})")

    return {"downloaded": success, "total": len(image_urls), "files": downloaded_files}


def build_manifest(
    *,
    target: dict,
    mode: str,
    order: str,
    output_dir: str,
    title: str,
    author: str,
    artifacts: Iterable[dict],
    stats: dict,
    warnings: list,
) -> dict:
    artifact_list = list(artifacts)
    return {
        "manifest_version": 1,
        "target": target,
        "mode": mode,
        "order": order,
        "output_dir": output_dir,
        "title": title,
        "author": author,
        "artifacts": artifact_list,
        "files": [artifact["path"] for artifact in artifact_list],
        "stats": stats,
        "warnings": warnings,
        "read_hint": "先读 manifest.json，再按需读 answer.json、default_comment.json、latest_comment.json 或对应 Markdown 文件。",
    }
