# Zhihu Archive MCP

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
/Users/gearup/Documents/Content_Archiver/.browser_data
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

## 旧脚本入口

如果还要手动跑脚本：

```bash
.venv/bin/python run.py
```

## 说明

- 这是本地工具，不是云服务
- 默认先落盘，再把文件路径回给上层
- 适合 Codex、MCP Router、其他支持 MCP 的客户端
