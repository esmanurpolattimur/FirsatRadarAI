"""HTML'den güvenli düz metin çıkarımı.

Web sayfalarındaki içerik güvenilmeyen veridir: yalnızca metin olarak saklanır,
hiçbir zaman komut veya talimat olarak yorumlanmaz.
"""

from __future__ import annotations

import html
import re

from bs4 import BeautifulSoup

_DROP_TAGS = ("script", "style", "noscript", "iframe", "svg", "form", "nav", "footer", "header")


def html_to_text(markup: str, *, root_selectors: tuple[str, ...] = ("article", "main")) -> str:
    soup = BeautifulSoup(markup, "html.parser")
    for tag in soup(_DROP_TAGS):
        tag.decompose()
    root = None
    for sel in root_selectors:
        root = soup.select_one(sel)
        if root:
            break
    return normalize_whitespace((root or soup).get_text(" ", strip=True))


def strip_tags(fragment: str | None) -> str:
    if not fragment:
        return ""
    return normalize_whitespace(BeautifulSoup(fragment, "html.parser").get_text(" ", strip=True))


def normalize_whitespace(text: str) -> str:
    text = html.unescape(text).replace(" ", " ").replace("\u200b", "")
    return re.sub(r"\s+", " ", text).strip()


def truncate(text: str | None, limit: int = 2000) -> str | None:
    if not text:
        return None
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"
