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
        for el in body.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "ul", "ol", "hr", "figure", "pre"], recursive=True):
            if el.find_parent("li"):
                continue
            if el.name == "figure" and el.find_parent(["p", "figure"]):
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

    def _render(self, node) -> str:
        if isinstance(node, self.NavigableString):
            return str(node)
        if not isinstance(node, self.Tag):
            return ""
        name = node.name.lower()
        if name == "img":
            return self._render_img(node)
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
