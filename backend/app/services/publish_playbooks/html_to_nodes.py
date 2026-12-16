"""Convert simple blog HTML into Telegraph Node list."""
from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any


_ALLOWED = {
    "a",
    "aside",
    "b",
    "blockquote",
    "br",
    "code",
    "em",
    "h3",
    "h4",
    "hr",
    "i",
    "li",
    "ol",
    "p",
    "pre",
    "s",
    "strong",
    "u",
    "ul",
}


class _NodeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root: list[Any] = []
        self.stack: list[list[Any]] = [self.root]
        self.tag_stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "br":
            self.stack[-1].append({"tag": "br"})
            return
        if tag == "hr":
            self.stack[-1].append({"tag": "hr"})
            return
        if tag not in _ALLOWED:
            # Skip unknown wrappers but keep parsing children into current stack
            self.tag_stack.append("")
            return
        node: dict[str, Any] = {"tag": tag, "children": []}
        attr_map = {k: v for k, v in attrs if v}
        if tag == "a" and attr_map.get("href"):
            node["attrs"] = {"href": attr_map["href"]}
        self.stack[-1].append(node)
        self.stack.append(node["children"])
        self.tag_stack.append(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if not self.tag_stack:
            return
        opened = self.tag_stack.pop()
        if opened:
            if len(self.stack) > 1:
                self.stack.pop()

    def handle_data(self, data: str) -> None:
        text = data.replace("\xa0", " ")
        if not text:
            return
        # Collapse pure whitespace between blocks to a single space only when inline
        if text.isspace():
            if self.stack[-1] and isinstance(self.stack[-1][-1], str):
                return
            text = " "
        self.stack[-1].append(text)


def html_to_telegraph_nodes(html: str) -> list[Any]:
    raw = (html or "").strip()
    if not raw:
        return [{"tag": "p", "children": ["(empty)"]}]
    # Ensure block structure
    if not re.search(r"<\s*p[\s>]", raw, re.I):
        raw = f"<p>{raw}</p>"
    parser = _NodeParser()
    try:
        parser.feed(raw)
        parser.close()
    except Exception:  # noqa: BLE001
        return [{"tag": "p", "children": [re.sub(r"<[^>]+>", "", raw)[:4000] or "(empty)"]}]
    nodes = _clean_nodes(parser.root)
    return nodes or [{"tag": "p", "children": [re.sub(r"<[^>]+>", "", raw)[:4000] or "(empty)"]}]


def _clean_nodes(nodes: list[Any]) -> list[Any]:
    out: list[Any] = []
    for n in nodes:
        if isinstance(n, str):
            t = n.strip()
            if t:
                out.append({"tag": "p", "children": [t]})
            continue
        if not isinstance(n, dict):
            continue
        children = n.get("children")
        if isinstance(children, list):
            n = dict(n)
            n["children"] = [c for c in children if c not in ("", None)]
            # Flatten empty containers
            if not n["children"] and n.get("tag") not in {"br", "hr"}:
                continue
        out.append(n)
    return out


def html_to_plain_markdown(html: str, *, title: str = "", target_url: str = "", anchor: str = "") -> str:
    """Rough HTML → markdown for paste-bin style publishers (Rentry)."""
    text = html or ""
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</p\s*>", "\n\n", text)
    text = re.sub(
        r'(?i)<a\s+[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        lambda m: f"[{re.sub('<[^>]+>', '', m.group(2)).strip() or m.group(1)}]({m.group(1)})",
        text,
    )
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    parts = []
    if title:
        parts.append(f"# {title}")
        parts.append("")
    parts.append(text)
    if target_url and anchor and target_url not in text:
        parts.append("")
        parts.append(f"[{anchor}]({target_url})")
    return "\n".join(parts).strip() + "\n"
