#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将 zhihu-archive 注册到本机 MCP Router。

作用：
1. 往 MCP Router 的本地数据库里写入/更新 zhihu-archive 服务
2. 给 Codex 的 router token 开通这个服务的访问权限
3. 生成本地备份，避免误操作后无法回退
"""

from __future__ import annotations

import json
import shutil
import sqlite3
import time
import uuid
from pathlib import Path


APP_SUPPORT_DIR = Path.home() / "Library" / "Application Support" / "MCP Router"
DB_PATH = APP_SUPPORT_DIR / "mcprouter.db"
CONFIG_PATH = APP_SUPPORT_DIR / "shared-config.json"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
MCP_COMMAND = PROJECT_ROOT / ".venv" / "bin" / "zhihu-archive-mcp"
SERVER_NAME = "zhihu-archive"
SERVER_DESCRIPTION = "Local Zhihu answer/comment archiver MCP"


def backup_file(path: Path) -> Path:
    timestamp = time.strftime("%Y%m%d-%H%M%S")
    backup_path = path.with_name(f"{path.name}.bak-{timestamp}")
    shutil.copy2(path, backup_path)
    return backup_path


def ensure_paths() -> None:
    if not DB_PATH.exists():
        raise SystemExit(f"未找到 MCP Router 数据库: {DB_PATH}")
    if not CONFIG_PATH.exists():
        raise SystemExit(f"未找到 MCP Router 配置: {CONFIG_PATH}")
    if not MCP_COMMAND.exists():
        raise SystemExit(f"未找到 MCP 启动命令: {MCP_COMMAND}")


def upsert_server() -> str:
    now = int(time.time())
    server_id = None

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "select id from servers where lower(name) = lower(?) limit 1",
            (SERVER_NAME,),
        ).fetchone()

        payload = {
            "name": SERVER_NAME,
            "command": str(MCP_COMMAND),
            "args": json.dumps([], ensure_ascii=False),
            "env": json.dumps({"PYTHONUNBUFFERED": "1"}, ensure_ascii=False),
            "auto_start": 1,
            "disabled": 0,
            "server_type": "local",
            "description": SERVER_DESCRIPTION,
            "required_params": json.dumps([], ensure_ascii=False),
            "tool_permissions": json.dumps({}, ensure_ascii=False),
            "updated_at": now,
        }

        if row is None:
            server_id = str(uuid.uuid4())
            conn.execute(
                """
                insert into servers (
                    id, name, command, args, env, auto_start, disabled,
                    auto_approve, context_path, server_type, remote_url, bearer_token,
                    input_params, description, version, latest_version,
                    verification_status, required_params, project_id,
                    tool_permissions, created_at, updated_at
                ) values (
                    :id, :name, :command, :args, :env, :auto_start, :disabled,
                    null, null, :server_type, null, null,
                    null, :description, null, null,
                    null, :required_params, null,
                    :tool_permissions, :created_at, :updated_at
                )
                """,
                {
                    **payload,
                    "id": server_id,
                    "created_at": now,
                },
            )
        else:
            server_id = row["id"]
            conn.execute(
                """
                update servers
                set command = :command,
                    args = :args,
                    env = :env,
                    auto_start = :auto_start,
                    disabled = :disabled,
                    server_type = :server_type,
                    description = :description,
                    required_params = :required_params,
                    tool_permissions = :tool_permissions,
                    updated_at = :updated_at
                where id = :id
                """,
                {
                    **payload,
                    "id": server_id,
                },
            )

        conn.commit()

    return server_id


def grant_codex_access(server_id: str) -> None:
    data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    changed = False

    for token in data.get("mcpApps", {}).get("tokens", []):
        if token.get("clientId") != "codex":
            continue
        access_map = token.setdefault("serverAccess", {})
        if access_map.get(server_id) is not True:
            access_map[server_id] = True
            changed = True

    if changed:
        data.setdefault("_meta", {})["lastModified"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    ensure_paths()
    db_backup = backup_file(DB_PATH)
    config_backup = backup_file(CONFIG_PATH)
    server_id = upsert_server()
    grant_codex_access(server_id)

    print("已写入 MCP Router")
    print(f"server_name: {SERVER_NAME}")
    print(f"server_id: {server_id}")
    print(f"command: {MCP_COMMAND}")
    print(f"db_backup: {db_backup}")
    print(f"config_backup: {config_backup}")


if __name__ == "__main__":
    main()
