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

    # 块级标签
    BLOCK_TAGS = [
        "h1", "h2", "h3", "h4", "h5", "h6",
        "p", "blockquote", "pre",
        "ul", "ol", "dl",
        "table",
        "figure", "video", "audio",
        "hr",
    ]
    SKIP_PARENTS = ["li", "blockquote", "table", "td", "th", "dt", "dd"]

    # 内联格式标签映射
    INLINE_FORMATS = {
        "strong": "**{}**",
        "b": "**{}**",
        "em": "*{}*",
        "i": "*{}*",
        "figcaption": "*{}*",
        "br": "  \n",
        "figure": "{}\n\n",
    }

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

        self._block_handlers = self._get_block_handlers()

    def _get_block_handlers(self):
        """块级元素处理器映射"""
        return {
            "h1": self._handle_heading, "h2": self._handle_heading,
            "h3": self._handle_heading, "h4": self._handle_heading,
            "h5": self._handle_heading, "h6": self._handle_heading,
            "p": self._handle_p,
            "ul": self._handle_list, "ol": self._handle_list,
            "hr": self._handle_hr,
            "figure": self._handle_figure,
            "pre": self._handle_pre,
            "blockquote": self._handle_blockquote,
            "table": self._handle_table,
            "dl": self._handle_dl,
            "video": self._handle_media, "audio": self._handle_media,
        }

    # ==================== 块级处理器 ====================

    def _handle_heading(self, el) -> List[str]:
        level = int(el.name[1])
        return [f"{'#' * level} {el.get_text(' ', strip=True)}", ""]

    def _handle_p(self, el) -> List[str]:
        text = self._render(el)
        if not text:
            return []
        if text in self.HR_TEXTS:
            return ["---", ""]
        if self.SECTION_RE.match(text):
            return [f"## {text}", ""]
        return [text, ""]

    def _handle_list(self, el) -> List[str]:
        lines = []
        is_ordered = el.name == "ol"
        for i, li in enumerate(el.find_all("li", recursive=False), 1):
            item = self._render(li)
            if item:
                lines.append(f"{i}. {item}" if is_ordered else f"- {item}")
        lines.append("")
        return lines

    def _handle_hr(self, el) -> List[str]:
        return ["---", ""]

    def _handle_figure(self, el) -> List[str]:
        img_md = self._render(el)
        return [img_md, ""] if img_md else []

    def _handle_pre(self, el) -> List[str]:
        code_el = el.find("code")
        code_text = (code_el or el).get_text()
        lang = ""
        if code_el and code_el.get("class"):
            for cls in code_el.get("class", []):
                if cls.startswith("language-"):
                    lang = cls[9:]
                    break
        return [f"```{lang}", code_text.rstrip(), "```", ""]

    def _handle_blockquote(self, el) -> List[str]:
        text = self._render(el)
        if not text:
            return []
        quoted = "\n".join(f"> {line}" if line.strip() else ">" for line in text.split("\n"))
        return [quoted, ""]

    def _handle_table(self, el) -> List[str]:
        table_md = self._render_table(el)
        return table_md + [""] if table_md else []

    def _handle_dl(self, el) -> List[str]:
        lines = []
        for child in el.children:
            if not isinstance(child, self.Tag):
                continue
            if child.name == "dt":
                lines.append(f"**{self._render(child)}**")
            elif child.name == "dd":
                lines.append(f": {self._render(child)}")
        lines.append("")
        return lines

    def _handle_media(self, el) -> List[str]:
        src = el.get("src") or ""
        source = el.find("source")
        if source:
            src = source.get("src") or src
        return [f"[{el.name}]({src})", ""] if src else []

    # ==================== 内联渲染器 ====================

    def _render(self, node) -> str:
        if isinstance(node, self.NavigableString):
            return str(node)
        if not isinstance(node, self.Tag):
            return ""

        name = node.name.lower()

        # 特殊处理器
        if name == "img":
            return self._render_img(node)
        if name == "a":
            return self._render_link(node)

        # 数学公式
        if node.get("data-formula"):
            return self._render_math(node)
        if "ztext-math" in node.get("class", []):
            inner = node.get_text(strip=True)
            return f"${inner}$" if inner else ""

        # 递归获取 inner
        inner = "".join(self._render(c) for c in node.children).strip()

        # 查表：简单格式标签
        fmt = self.INLINE_FORMATS.get(name)
        if fmt:
            return fmt if name == "br" else (fmt.format(inner) if inner else "")

        return inner

    def _render_link(self, node) -> str:
        href = node.get("href")
        inner = "".join(self._render(c) for c in node.children).strip()
        if not href:
            return inner
        return f"[{inner or href}]({href})"

    def _render_math(self, node) -> str:
        latex = node.get("data-formula")
        parent = node.parent
        is_block = parent and parent.name == "p" and len(list(parent.children)) == 1
        if is_block:
            return f"\n\n$$\n{latex}\n$$\n\n"
        return f"${latex}$"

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
        for tr in table.find_all("tr"):
            cells = []
            for cell in tr.find_all(["th", "td"], recursive=False):
                cell_text = self._render(cell).replace("|", "\\|").replace("\n", " ").strip()
                cells.append(cell_text)
            if cells:
                rows.append("| " + " | ".join(cells) + " |")

        if not rows:
            return []

        col_count = rows[0].count("|") - 1
        if col_count <= 0:
            return rows
        sep = "|" + "|".join(["---"] * col_count) + "|"
        return [rows[0], sep] + rows[1:]

    # ==================== 主流程 ====================

    def convert(self) -> str:
        if not self.soup:
            return ""
        body = self.soup.body or self.soup
        lines = []
        for el in body.find_all(self.BLOCK_TAGS, recursive=True):
            if el.find_parent(self.SKIP_PARENTS):
                continue
            if el.name == "figure" and el.find_parent("figure"):
                continue
            self._process_element(el, lines)
        return self._clean_lines(lines)

    def _process_element(self, el, lines):
        handler = self._block_handlers.get(el.name.lower())
        if handler:
            lines.extend(handler(el))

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
