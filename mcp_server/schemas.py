# -*- coding: utf-8 -*-
"""
MCP 输入输出结构。

只用标准库，避免本地环境没有 `pydantic` 时导入失败。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class CodexSummary:
    tool: str
    status: str
    headline: str
    needs_user_action: bool = False
    next_action: str = ""
    output_dir: Optional[str] = None
    primary_output: Optional[str] = None
    output_files: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class LoginStatusResult:
    ok: bool
    logged_in: bool
    login_dir: str
    entry_url: str
    message: str
    codex_summary: Dict[str, Any]
    login_performed: bool = False
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ExportResult:
    ok: bool
    status: str
    target: Optional[Dict[str, Any]] = None
    title: str = ""
    author: str = ""
    output_dir: Optional[str] = None
    folder_name: Optional[str] = None
    manifest_path: Optional[str] = None
    primary_output: Optional[str] = None
    artifacts: List[Dict[str, Any]] = field(default_factory=list)
    files: List[str] = field(default_factory=list)
    stats: Dict[str, Any] = field(default_factory=dict)
    preview: Optional[Dict[str, Any]] = None
    answer_markdown: Optional[str] = None
    default_comment_markdown: Optional[str] = None
    latest_comment_markdown: Optional[str] = None
    message: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    codex_summary: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
