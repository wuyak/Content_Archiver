# -*- coding: utf-8 -*-
"""
统一控制台输出。

说明：
- MCP stdio 模式下不能往 stdout 乱写内容，否则会污染协议数据流
- 因此复用层统一写 stderr
"""

from __future__ import annotations

import sys
from typing import Any


def console_print(*args: Any, sep: str = " ", end: str = "\n", flush: bool = False) -> None:
    text = sep.join(str(arg) for arg in args)
    sys.stderr.write(text + end)
    if flush:
        sys.stderr.flush()

