# Zhihu Archive MCP

> 整理备注（2026-07-05）：当前目录是带浏览器登录态的 dirty 采集仓。`.browser_data/`、`output/`、`config.yaml` 与 `mcp_server/` / `services/` / `tests/` 一起构成真实运行现场；`docs/history/helloagents/` 承接历史过程记录；项目内 `.venv/` 已在整理时删除，后续如需运行按下方步骤现建即可。本轮不清浏览器状态、不改采集配置。

本项目提供一个本地 MCP 服务 `zhihu-archive`，用于抓取知乎回答、专栏和评论，并把结果保存到本地文件，方便 Codex 或其他 LLM 继续读取。

## 支持

- 回答：`https://www.zhihu.com/question/.../answer/...`
- 专栏：`https://zhuanlan.zhihu.com/p/...`
- 正文、评论、图片下载

## MCP 工具

登录模块：

- `zhihu_archive_login_status`
- `zhihu_archive_login`
- `zhihu_archive_ensure_login`

抓取模块：

- `zhihu_archive_validate_url`
- `zhihu_archive_probe`
- `zhihu_archive_get_answer`
- `zhihu_archive_get_comments`
- `zhihu_archive_run`

## 推荐调用顺序

1. `zhihu_archive_ensure_login`
2. （可选）`zhihu_archive_probe`
3. `zhihu_archive_run`
3. 先读 `manifest.json`
4. 再按需读 `answer.json`、评论 JSON、Markdown

## 验证墙 / 人工接管

已登录也可能撞上知乎安全验证（常见会跳到 `account/unhuman` 之类的页面）。

目前处理逻辑：

- `zhihu_archive_probe`：几秒内判断目标页是否被拦；命中验证会直接返回 `status=blocked`。
- `zhihu_archive_get_answer` / `zhihu_archive_get_comments`：默认走“轻工具”语义；命中验证时直接快速返回 `status=blocked`，不默认打开人工接管浏览器。
- `zhihu_archive_run`：默认先 probe；如果被拦且 `takeover_on_blocked=true`，会打开普通浏览器等你手动完成验证，然后自动重试一次。
- 如果还是返回 `status=blocked`，一般是验证没完成或等待超时了，重新跑一次即可。

## 安装

```bash
uv python install 3.11
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -e .
.venv/bin/python -m playwright install chromium
```

## 启动

```bash
.venv/bin/zhihu-archive-mcp
```

## 接到 Codex

```bash
codex mcp add zhihu-archive --env PYTHONUNBUFFERED=1 -- /ABSOLUTE/PATH/TO/Content_Archiver/.venv/bin/zhihu-archive-mcp
```

## 接到 MCP Router

```bash
.venv/bin/python scripts/install_mcp_router.py
```

如果你走统一入口，就让 Codex 只连 `mcp-router`。

## 登录态

登录状态保存在：

```bash
./.browser_data
```

登录一次后，后面一般可以直接复用。

## 输出

默认输出到项目里的 `output/` 目录。

典型结果：

```text
output/
└── 作者_标题/
    ├── answer.md
    ├── answer.json
    ├── default_comment.json
    ├── latest_comment.json
    ├── manifest.json
    └── images/
```

建议先读 `manifest.json`。

## 目录补充

- `.browser_data/`：浏览器登录态与本地会话状态，高保护区
- `output/`：抓取结果与校验留痕区
- `docs/history/helloagents/`：历史方案包与过程记录，不是当前运行入口

## 旧脚本入口

如果还要手动跑脚本：

```bash
.venv/bin/python run.py
```

## 说明

- 这是本地工具，不是云服务
- 默认先落盘，再把文件路径回给上层
- 适合 Codex、MCP Router、其他支持 MCP 的客户端
- 当前已验证：在不恢复项目内 `.venv/` 的前提下，可用 `uv run --no-project --python 3.11 ... python -m unittest discover -s tests` 做临时依赖验证；默认系统 `python3` 仍是 `3.9`，不适合作为本仓测试入口
