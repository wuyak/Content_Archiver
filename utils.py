# -*- coding: utf-8 -*-
"""
HTML 转换工具
"""

import re
from typing import List


class HtmlConverter:
    """HTML 转 Markdown"""

    EXT_MAP = {".png": ".png", ".gif": ".gif", ".webp": ".webp"}
    HR_TEXTS = {"---", "———", "-" * 86}
    SECTION_RE = re.compile(r"^\s*[第]?[一二三四五六七八九十百千零〇两]+[、.．]\s*.+")

    # 块级标签：完整覆盖 HTML5 块级元素
    BLOCK_TAGS = [
        "h1", "h2", "h3", "h4", "h5", "h6",  # 标题
        "p", "blockquote", "pre",             # 文本块
        "ul", "ol", "dl",                     # 列表
        "table",                              # 表格
        "figure", "video", "audio",           # 媒体
        "hr",                                 # 分隔
        # div/section/article 只是容器，不单独处理
    ]
    # 跳过这些父元素内的子块级元素（由父元素统一处理）
    SKIP_PARENTS = ["li", "blockquote", "table", "td", "th", "dt", "dd"]

    def __init__(self, html: str, extract_images: bool = False):
        self.extract_images = extract_images
        self.images = []
        self._img_idx = 0

        try:
            from bs4 import BeautifulSoup, NavigableString, Tag
            self.NavigableString = NavigableString
            self.Tag = Tag
            self.soup = BeautifulSoup(html or "", "lxml")
            for t in self.soup(["script", "style"]):
                t.decompose()
        except ImportError:
            self.soup = None

    def convert(self) -> str:
        if not self.soup:
            return ""
        body = self.soup.body or self.soup
        lines = []
        for el in body.find_all(self.BLOCK_TAGS, recursive=True):
            # 跳过已由父元素处理的子元素
            if el.find_parent(self.SKIP_PARENTS):
                continue
            # figure 嵌套跳过
            if el.name == "figure" and el.find_parent("figure"):
                continue
            self._process_element(el, lines)
        return self._clean_lines(lines)

    def _process_element(self, el, lines):
        name = el.name.lower()
        if name.startswith("h") and name[1].isdigit():
            lines.extend([f"{'#' * int(name[1])} {el.get_text(' ', strip=True)}", ""])
        elif name == "p":
            text = self._render(el)
            if text:
                lines.append("---" if text in self.HR_TEXTS else f"## {text}" if self.SECTION_RE.match(text) else text)
                lines.append("")
        elif name in ("ul", "ol"):
            for i, li in enumerate(el.find_all("li", recursive=False), 1):
                item = self._render(li)
                if item:
                    lines.append(f"{i}. {item}" if name == "ol" else f"- {item}")
            lines.append("")
        elif name == "hr":
            lines.extend(["---", ""])
        elif name == "figure":
            img_md = self._render(el)
            if img_md:
                lines.extend([img_md, ""])
        elif name == "pre":
            code_el = el.find("code")
            code_text = (code_el or el).get_text()
            lang = ""
            if code_el and code_el.get("class"):
                for cls in code_el.get("class", []):
                    if cls.startswith("language-"):
                        lang = cls[9:]
                        break
            lines.extend([f"```{lang}", code_text.rstrip(), "```", ""])
        # === 新增标签处理 ===
        elif name == "blockquote":
            text = self._render(el)
            if text:
                quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in text.split("\n"))
                lines.extend([quoted, ""])
        elif name == "table":
            table_md = self._render_table(el)
            if table_md:
                lines.extend(table_md)
                lines.append("")
        elif name == "dl":
            for child in el.children:
                if not isinstance(child, self.Tag):
                    continue
                if child.name == "dt":
                    lines.append(f"**{self._render(child)}**")
                elif child.name == "dd":
                    lines.append(f": {self._render(child)}")
            lines.append("")
        elif name in ("video", "audio"):
            # 提取媒体源链接
            src = el.get("src") or ""
            source = el.find("source")
            if source:
                src = source.get("src") or src
            if src:
                lines.extend([f"[{name}]({src})", ""])

    def _render(self, node) -> str:
        if isinstance(node, self.NavigableString):
            return str(node)
        if not isinstance(node, self.Tag):
            return ""
        name = node.name.lower()
        if name == "img":
            return self._render_img(node)
        # 数学公式处理：知乎使用 data-formula 存储 LaTeX
        if node.get("data-formula"):
            latex = node.get("data-formula")
            # 判断是否为块级公式（通常独占一行或较长）
            parent = node.parent
            is_block = (parent and parent.name == "p" and
                       len(list(parent.children)) == 1)
            if is_block:
                return f"\n\n$$\n{latex}\n$$\n\n"
            return f"${latex}$"
        # ztext-math 类但没有 data-formula 的备用处理
        if "ztext-math" in node.get("class", []):
            inner = node.get_text(strip=True)
            if inner:
                return f"${inner}$"
        inner = "".join(self._render(c) for c in node.children).strip()
        if name in ("strong", "b"):
            return f"**{inner}**" if inner else ""
        if name in ("em", "i", "figcaption"):
            return f"*{inner}*" if inner else ""
        if name == "a" and node.get("href"):
            return f"[{inner or node['href']}]({node['href']})"
        if name == "br":
            return "  \n"
        if name == "figure":
            return inner + "\n\n"
        return inner

    def _render_img(self, node) -> str:
        if node.find_parent("noscript"):
            return ""
        img_url = node.get("data-original") or node.get("data-actualsrc") or node.get("src") or ""
        if not img_url or img_url.startswith("data:"):
            return ""
        if self.extract_images:
            self._img_idx += 1
            ext = next((e for k, e in self.EXT_MAP.items() if k in img_url.lower()), ".jpg")
            filename = f"{self._img_idx}{ext}"
            self.images.append((img_url, filename))
            return f"![{node.get('alt', '')}](./images/{filename})\n\n"
        return f"![{node.get('alt', '')}]({img_url})\n\n"

    def _render_table(self, table) -> List[str]:
        """表格转 Markdown"""
        rows = []
        # 优先查找 tbody/thead 内的 tr，否则直接查找
        for tr in table.find_all("tr"):
            cells = []
            for cell in tr.find_all(["th", "td"], recursive=False):
                cell_text = self._render(cell).replace("|", "\\|").replace("\n", " ").strip()
                cells.append(cell_text)
            if cells:
                rows.append("| " + " | ".join(cells) + " |")

        if not rows:
            return []

        # 生成分隔行
        col_count = rows[0].count("|") - 1
        if col_count <= 0:
            return rows
        sep = "|" + "|".join(["---"] * col_count) + "|"
        return [rows[0], sep] + rows[1:]

    @staticmethod
    def _clean_lines(lines: List[str]) -> str:
        cleaned, prev_blank = [], False
        for line in lines:
            if not line.strip():
                if not prev_blank:
                    cleaned.append("")
                    prev_blank = True
            else:
                cleaned.append(line.rstrip())
                prev_blank = False
        return "\n".join(cleaned).strip()


def html_to_markdown(html: str) -> str:
    return HtmlConverter(html).convert()


def html_to_text(html: str) -> str:
    """HTML 转纯文本"""
    text = re.sub(r'<br\s*/?>', '\n', html)
    text = re.sub(r'<[^>]+>', '', text)
    for old, new in [('&nbsp;', ' '), ('&lt;', '<'), ('&gt;', '>'), ('&amp;', '&')]:
        text = text.replace(old, new)
    return text.strip()
