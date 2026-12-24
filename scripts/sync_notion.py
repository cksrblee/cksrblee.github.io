#!/usr/bin/env python3
"""Sync Projects and Writing from Notion into cksrblee.github.io.

Pure Python 3 standard-library implementation using Notion REST API 2022-06-28.
Preserves manual entries in projects.json (e.g., situgraph) and never overwrites
custom project pages lacking the generated-by marker.
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
PROJECTS_JSON = ROOT / "projects.json"
PROJECTS_DIR = ROOT / "projects"
POSTS_DIR = ROOT / "posts"
POSTS_ASSETS_DIR = ROOT / "assets" / "posts"

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"
DEFAULT_PROJECTS_DB_ID = "1da9dbf5-f903-4820-b135-47722426831e"
DEFAULT_WRITING_DB_ID = ""
GENERATED_MARKER = "<!-- generated-by: sync_notion.py -->"
MAX_VIDEO_BYTES = 15 * 1024 * 1024

KNOWN_PROJECT_SLUGS = {
    "3c9d939ab8c2807eb818f982a5cf86bb": "aeroloop",
    "3c1d939ab8c2805fbaabf56ecceaf266": "dnb-ai-management-strategy",
    "268d939ab8c280899db1e536f3468357": "bookaroon",
    "120d939ab8c28022afa0dab479e973b8": "buddyz",
    "16887f0cd5794534aecc6ec6a871233d": "novel-autogen",
    "5366f0fe698640c5bf6b69367ddf6c6c": "bid-am",
    "3c19c12e7ec549b9b881e58f3bde5388": "auto-patent",
    "a8c567a4884345bb8c3d9397937e8c1d": "pav-competition-2022",
    "33a070575adb4bee82078f9ffb969d4f": "patient-medication-guidance",
}

MANUAL_PROJECT_SLUGS = {"situgraph"}

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif", ".svg"}
VIDEO_EXTS = {".mp4", ".webm"}
SKIP_PROJECT_STATUSES = {"draft", "archived", "idea"}
PUBLISH_WRITING_STATUSES = {"published", "done"}
VALID_TIERS = ("featured", "standard", "mini", "compact")
TIER_PRIORITY = {"featured": 0, "standard": 1, "mini": 2, "compact": 3}
TIER_ALIASES = {
    "featured": "featured",
    "highlight": "featured",
    "highlighted": "featured",
    "top": "featured",
    "high": "featured",
    "major": "featured",
    "key": "featured",
    "p0": "featured",
    "p1": "featured",
    "tier1": "featured",
    "tier 1": "featured",
    "tier-1": "featured",
    "1": "featured",
    "핵심": "featured",
    "대표": "featured",
    "중요": "featured",
    "상": "featured",
    "standard": "standard",
    "normal": "standard",
    "medium": "standard",
    "mid": "standard",
    "default": "standard",
    "p2": "standard",
    "tier2": "standard",
    "tier 2": "standard",
    "tier-2": "standard",
    "2": "standard",
    "일반": "standard",
    "보통": "standard",
    "중": "standard",
    "compact": "compact",
    "other": "compact",
    "minor": "compact",
    "low": "compact",
    "archive": "compact",
    "small": "compact",
    "p3": "compact",
    "tier3": "compact",
    "tier 3": "compact",
    "tier-3": "compact",
    "3": "compact",
    "기타": "compact",
    "간략": "compact",
    "보조": "compact",
    "하": "compact",
    "mini": "mini",
    "inline": "mini",
    "row": "mini",
}
_TIER_STRIP_CHARS = "⭐★☆🔥📌 \t\r\n"
_TIER_PREFIX_RE = re.compile(r"^(?:tier|importance|priority|중요도|레벨)\s*[:=/]\s*", re.IGNORECASE)


def normalize_id(raw: str) -> str:
    return re.sub(r"[^0-9a-fA-F]", "", raw or "").lower()


def slugify(text: str, fallback: str = "item") -> str:
    s = (text or "").lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    return s[:64] or fallback


def safe_filename(name: str, default_ext: str = "") -> str:
    base = Path(urllib.parse.unquote(name or "file")).name
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", base).strip(".-")
    if not base:
        base = "file"
    if default_ext and not Path(base).suffix:
        base += default_ext
    return base


def yaml_quote(value: str) -> str:
    val = (value or "").replace("\r", " ").replace("\n", " ").strip()
    if not val:
        return '""'
    if re.search(r'[:#\[\]{}&*!|>\'"%@`]|^\s|\s$', val):
        return json.dumps(val, ensure_ascii=False)
    return val


def is_valid_media_bytes(data: bytes, ext: str) -> bool:
    if not data:
        return False
    head = data[:64].lstrip()
    if head.startswith((b"<?xml", b"<Error", b"<!DOCTYPE html", b"<html")):
        return ext == ".svg" and b"<svg" in data[:1024].lower()
    ext = ext.lower()
    if ext == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in (".jpg", ".jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if ext == ".gif":
        return data[:6] in (b"GIF87a", b"GIF89a")
    if ext == ".webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if ext == ".pdf":
        return data.startswith(b"%PDF")
    if ext in VIDEO_EXTS:
        return len(data) >= 12 and (data[4:8] == b"ftyp" or data.startswith(b"\x1a\x45\xdf\xa3"))
    return True


def guess_ext(url: str, fallback: str = ".png") -> str:
    path = urllib.parse.unquote(urllib.parse.urlsplit(url or "").path)
    ext = Path(path).suffix.lower()
    if ext in IMAGE_EXTS or ext in VIDEO_EXTS or ext == ".pdf":
        return ".jpg" if ext == ".jpeg" else ext
    return fallback


class NotionClient:
    def __init__(self, token: str):
        self.token = token

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{NOTION_API_BASE}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Notion-Version": NOTION_VERSION,
                "Content-Type": "application/json",
                "User-Agent": "cksrblee-github-io-sync/1.0",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"Notion API {method} {path} failed ({e.code}): {detail}") from e

    def query_database(self, db_id: str) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            payload: dict[str, Any] = {"page_size": 100}
            if cursor:
                payload["start_cursor"] = cursor
            res = self._request("POST", f"/databases/{db_id}/query", payload)
            results.extend(res.get("results", []))
            if not res.get("has_more"):
                break
            cursor = res.get("next_cursor")
            if not cursor:
                break
        return results

    def get_block_children(self, block_id: str, recursive: bool = True) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        cursor: str | None = None
        while True:
            qs = "?page_size=100" + (f"&start_cursor={urllib.parse.quote(cursor)}" if cursor else "")
            res = self._request("GET", f"/blocks/{block_id}/children{qs}")
            batch = res.get("results", [])
            for blk in batch:
                if recursive and blk.get("has_children"):
                    blk["children"] = self.get_block_children(blk["id"], recursive=True)
                results.append(blk)
            if not res.get("has_more"):
                break
            cursor = res.get("next_cursor")
            if not cursor:
                break
        return results


def download_file(url: str, dest: Path, max_bytes: int | None = None) -> bool:
    """Download a remote file locally with header validation."""
    if not url:
        return False
    ext = dest.suffix.lower()
    try:
        if max_bytes is not None:
            size = _probe_content_length(url)
            if size is not None and size > max_bytes:
                print(f"  Skipping large file ({size / (1024 * 1024):.1f} MB): {dest.name}")
                return False
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = resp.read()
        if max_bytes is not None and len(data) > max_bytes:
            print(f"  Skipping oversized download ({len(data) / (1024 * 1024):.1f} MB): {dest.name}")
            return False
        if not is_valid_media_bytes(data, ext):
            print(f"  Invalid media payload for {dest.name}; skipping.")
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return True
    except Exception as exc:
        print(f"  Failed downloading {dest.name}: {exc}")
        return False


def _probe_content_length(url: str) -> int | None:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            val = resp.headers.get("Content-Length")
            if val and val.isdigit():
                return int(val)
    except urllib.error.HTTPError:
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Mozilla/5.0", "Range": "bytes=0-15"}
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                cr = resp.headers.get("Content-Range", "")
                if "/" in cr:
                    total = cr.split("/")[-1].strip()
                    if total.isdigit():
                        return int(total)
        except Exception:
            return None
    except Exception:
        return None
    return None


def prop_plain_text(prop: dict[str, Any] | None) -> str:
    if not prop:
        return ""
    ptype = prop.get("type")
    if ptype in ("title", "rich_text"):
        return "".join(t.get("plain_text", "") for t in (prop.get(ptype) or [])).strip()
    if ptype == "select":
        sel = prop.get("select")
        return (sel.get("name") or "").strip() if sel else ""
    if ptype == "status":
        st = prop.get("status")
        return (st.get("name") or "").strip() if st else ""
    if ptype == "date":
        dt = prop.get("date")
        return (dt.get("start") or "").strip() if dt else ""
    if ptype == "url":
        return (prop.get("url") or "").strip()
    if ptype == "number":
        num = prop.get("number")
        return "" if num is None else str(num)
    return ""


def prop_multi_select(prop: dict[str, Any] | None) -> list[str]:
    if not prop or prop.get("type") != "multi_select":
        return []
    return [o.get("name", "").strip() for o in (prop.get("multi_select") or []) if o.get("name")]


def prop_checkbox(prop: dict[str, Any] | None) -> bool:
    if not prop or prop.get("type") != "checkbox":
        return False
    return bool(prop.get("checkbox"))


def prop_number(prop: dict[str, Any] | None) -> float | None:
    if not prop or prop.get("type") != "number":
        return None
    val = prop.get("number")
    return float(val) if val is not None else None


def parse_tier_value(raw: str) -> str:
    trimmed = (raw or "").strip()
    if not trimmed:
        return ""
    if all(ch in "⭐★" for ch in trimmed):
        return "featured"
    cleaned = re.sub(r"\s+", " ", trimmed.strip(_TIER_STRIP_CHARS)).lower()
    if cleaned in TIER_ALIASES:
        return TIER_ALIASES[cleaned]
    stripped = _TIER_PREFIX_RE.sub("", cleaned).strip(_TIER_STRIP_CHARS)
    stripped = re.sub(r"\s+", " ", stripped).lower()
    return TIER_ALIASES.get(stripped, "")


def extract_tier_from_tags(raw_tags: list[str]) -> tuple[str, list[str]]:
    best_tier = ""
    display_tags: list[str] = []
    for tag in raw_tags:
        matched = parse_tier_value(tag)
        if matched:
            if not best_tier or TIER_PRIORITY[matched] < TIER_PRIORITY[best_tier]:
                best_tier = matched
        else:
            display_tags.append(tag)
    return best_tier, display_tags


def find_prop(props: dict[str, Any], *names: str) -> dict[str, Any] | None:
    lower_map = {k.lower(): v for k, v in props.items()}
    for name in names:
        if name.lower() in lower_map:
            return lower_map[name.lower()]
    return None


def file_obj_url(file_obj: dict[str, Any] | None) -> str:
    if not file_obj:
        return ""
    ftype = file_obj.get("type")
    if ftype == "file":
        return (file_obj.get("file") or {}).get("url", "")
    if ftype == "external":
        return (file_obj.get("external") or {}).get("url", "")
    return ""


def rich_text_to_plain(rich_text: list[dict[str, Any]] | None) -> str:
    return "".join(span.get("plain_text", "") for span in (rich_text or []))


def rich_text_to_md(rich_text: list[dict[str, Any]] | None) -> str:
    """Convert Notion rich_text spans to Markdown."""
    parts: list[str] = []
    for span in rich_text or []:
        stype = span.get("type", "text")
        if stype == "equation":
            expr = ((span.get("equation") or {}).get("expression") or "").strip()
            parts.append(f"${expr}$" if expr else "")
            continue
        text = span.get("plain_text", "")
        if not text:
            continue
        ann = span.get("annotations") or {}
        href = span.get("href") or ((span.get("text") or {}).get("link") or {}).get("url")
        chunk = text
        if ann.get("code"):
            tick = "``" if "`" in chunk else "`"
            chunk = f"{tick}{chunk}{tick}"
        else:
            if ann.get("bold") and ann.get("italic"):
                chunk = f"***{chunk}***"
            elif ann.get("bold"):
                chunk = f"**{chunk}**"
            elif ann.get("italic"):
                chunk = f"*{chunk}*"
            if ann.get("strikethrough"):
                chunk = f"~~{chunk}~~"
        if href:
            chunk = f"[{chunk}]({href})"
        parts.append(chunk)
    return "".join(parts)


def blocks_to_markdown(
    blocks: list[dict[str, Any]],
    media_dir: Path | None = None,
    media_url_prefix: str = "",
    download_fn: Callable[[str, Path, int | None], bool] = download_file,
    _indent: int = 0,
    _counter: list[int] | None = None,
) -> str:
    """Convert a tree of Notion blocks into clean Markdown."""
    if _counter is None:
        _counter = [0]
    lines: list[str] = []
    pad = "  " * _indent
    prefix = media_url_prefix.rstrip("/")

    for idx, blk in enumerate(blocks):
        btype = blk.get("type")
        data = blk.get(btype) or {}
        children = blk.get("children") or []

        if btype == "paragraph":
            text = rich_text_to_md(data.get("rich_text"))
            if text:
                lines.append(f"{pad}{text}")
                if not _indent:
                    lines.append("")
        elif btype == "heading_1":
            lines.append(f"# {rich_text_to_md(data.get('rich_text'))}")
            lines.append("")
        elif btype == "heading_2":
            lines.append(f"## {rich_text_to_md(data.get('rich_text'))}")
            lines.append("")
        elif btype == "heading_3":
            lines.append(f"### {rich_text_to_md(data.get('rich_text'))}")
            lines.append("")
        elif btype == "bulleted_list_item":
            lines.append(f"{pad}- {rich_text_to_md(data.get('rich_text'))}")
            if children:
                sub = blocks_to_markdown(children, media_dir, media_url_prefix, download_fn, _indent + 1, _counter)
                if sub:
                    lines.append(sub)
            if not _indent and (idx + 1 >= len(blocks) or blocks[idx + 1].get("type") != "bulleted_list_item"):
                lines.append("")
        elif btype == "numbered_list_item":
            lines.append(f"{pad}1. {rich_text_to_md(data.get('rich_text'))}")
            if children:
                sub = blocks_to_markdown(children, media_dir, media_url_prefix, download_fn, _indent + 1, _counter)
                if sub:
                    lines.append(sub)
            if not _indent and (idx + 1 >= len(blocks) or blocks[idx + 1].get("type") != "numbered_list_item"):
                lines.append("")
        elif btype == "to_do":
            mark = "x" if data.get("checked") else " "
            lines.append(f"{pad}- [{mark}] {rich_text_to_md(data.get('rich_text'))}")
            if not _indent and (idx + 1 >= len(blocks) or blocks[idx + 1].get("type") != "to_do"):
                lines.append("")
        elif btype == "quote":
            qtext = rich_text_to_md(data.get("rich_text"))
            for ql in qtext.splitlines() or [""]:
                lines.append(f"{pad}> {ql}")
            lines.append("")
        elif btype == "callout":
            icon = ((data.get("icon") or {}).get("emoji") or "").strip()
            head = f"{icon} " if icon else ""
            ctext = rich_text_to_md(data.get("rich_text"))
            if ctext:
                lines.append(f"{pad}> {head}{ctext}")
            if children:
                sub = blocks_to_markdown(children, media_dir, media_url_prefix, download_fn, 0, _counter)
                for sl in sub.splitlines():
                    lines.append(f"{pad}> {sl}" if sl else f"{pad}>")
            lines.append("")
        elif btype == "code":
            lang = (data.get("language") or "").strip()
            if lang == "plain text":
                lang = ""
            code = rich_text_to_plain(data.get("rich_text"))
            lines.append(f"{pad}```{lang}")
            lines.append(code)
            lines.append(f"{pad}```")
            lines.append("")
        elif btype == "equation":
            expr = (data.get("expression") or "").strip()
            if expr:
                lines.append(f"{pad}$$")
                lines.append(expr)
                lines.append(f"{pad}$$")
                lines.append("")
        elif btype == "divider":
            lines.append("---")
            lines.append("")
        elif btype == "table":
            rows = [c for c in children if c.get("type") == "table_row"]
            if rows:
                md_rows = []
                for r in rows:
                    cells = (r.get("table_row") or {}).get("cells") or []
                    rendered = [rich_text_to_md(cell).replace("|", "\\|").replace("\n", " ") for cell in cells]
                    md_rows.append(rendered)
                width = max(len(r) for r in md_rows)
                for r_idx, row in enumerate(md_rows):
                    padded = row + [""] * (width - len(row))
                    lines.append("| " + " | ".join(padded) + " |")
                    if r_idx == 0:
                        lines.append("| " + " | ".join("---" for _ in range(width)) + " |")
                lines.append("")
        elif btype in ("bookmark", "link_preview"):
            url = (data.get("url") or "").strip()
            caption = rich_text_to_plain(data.get("caption"))
            if url:
                label = caption or url
                lines.append(f"{pad}[{label}]({url})")
                lines.append("")
        elif btype == "video":
            url = file_obj_url(data)
            if url:
                if data.get("type") == "file" and media_dir is not None:
                    _counter[0] += 1
                    ext = guess_ext(url, ".mp4")
                    fname = f"video-{_counter[0]:02d}{ext}"
                    if download_fn(url, media_dir / fname, MAX_VIDEO_BYTES):
                        src = f"{prefix}/{fname}" if prefix else fname
                        lines.append(f'<video controls preload="metadata" playsinline src="{src}"></video>')
                        lines.append("")
                else:
                    lines.append(f"{pad}[Watch video]({url})")
                    lines.append("")
        elif btype == "image":
            url = file_obj_url(data)
            caption = rich_text_to_plain(data.get("caption"))
            if url:
                target = url
                if data.get("type") == "file" and media_dir is not None:
                    _counter[0] += 1
                    ext = guess_ext(url, ".png")
                    fname = f"img-{_counter[0]:02d}{ext}"
                    if download_fn(url, media_dir / fname, None):
                        target = f"{prefix}/{fname}" if prefix else fname
                    else:
                        target = ""
                if target:
                    alt = caption or "Image"
                    lines.append(f"{pad}![{alt}]({target})")
                    lines.append("")
        elif btype == "pdf":
            url = file_obj_url(data)
            caption = rich_text_to_plain(data.get("caption"))
            if url:
                target = url
                if data.get("type") == "file" and media_dir is not None:
                    _counter[0] += 1
                    fname = f"doc-{_counter[0]:02d}.pdf"
                    if download_fn(url, media_dir / fname, MAX_VIDEO_BYTES):
                        target = f"{prefix}/{fname}" if prefix else fname
                    else:
                        target = ""
                if target:
                    label = caption or "Open PDF"
                    lines.append(f"{pad}[{label}]({target})")
                    lines.append("")
        elif children:
            sub = blocks_to_markdown(children, media_dir, media_url_prefix, download_fn, _indent, _counter)
            if sub:
                lines.append(sub)

    return "\n".join(lines).rstrip()


def walk_blocks(blocks: list[dict[str, Any]]):
    for blk in blocks:
        yield blk
        children = blk.get("children") or []
        if children:
            yield from walk_blocks(children)


def classify_url(url: str) -> str:
    host = urllib.parse.urlsplit(url).netloc.lower()
    if "github.com" in host:
        return "code"
    if "youtu.be" in host or "youtube.com" in host or "vimeo.com" in host:
        return "video"
    if any(k in host for k in ("newsis.com", "businesskorea.co.kr", "yna.co.kr", "joongang.co.kr", "arxiv.org")):
        return "article"
    return "site"


def render_project_detail_html(entry: dict[str, Any], blocks: list[dict[str, Any]], slug: str) -> str:
    """Render a simple, clean static detail page for a Notion-managed project."""
    title = html_lib.escape(entry["title"])
    summary = html_lib.escape(entry.get("summary") or "")
    meta_bits = []
    if entry.get("year"):
        meta_bits.append(html_lib.escape(str(entry["year"])))
    if entry.get("award"):
        meta_bits.append(html_lib.escape(str(entry["award"])))
    if entry.get("tags"):
        meta_bits.extend(html_lib.escape(str(t)) for t in entry["tags"])
    meta_line = " · ".join(meta_bits)

    media_dir = PROJECTS_DIR / slug / "media"
    md_body = blocks_to_markdown(blocks, media_dir=media_dir, media_url_prefix="media")
    body_html = _markdown_to_basic_html(md_body)

    links_html = []
    for key, label in (("site", "Live site"), ("video", "Video"), ("code", "Code"), ("article", "Article")):
        href = entry.get(key) or ""
        if href:
            links_html.append(f'<a href="{html_lib.escape(href, quote=True)}">{label}</a>')
    links_block = f'<div class="links">{"".join(links_html)}</div>' if links_html else ""

    return f"""<!doctype html>
{GENERATED_MARKER}
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title} · Changyu Lee</title>
  <meta name="description" content="{summary or title}">
  <meta name="theme-color" content="#F4F8F2">
  <link rel="icon" type="image/svg+xml" href="../../favicon.svg">
  <link rel="stylesheet" href="../../assets/css/style.css?v=20261219d">
</head>
<body>
  <main class="reading">
    <nav class="subnav" aria-label="Home"><a href="../../index.html#projects">← Projects</a><a href="../../index.html">Changyu Lee</a></nav>
    <article>
      <header>
        {f'<p class="byline">{meta_line}</p>' if meta_line else ''}
        <h1>{title}</h1>
        {links_block}
      </header>
      <div class="post-content">
        {body_html}
      </div>
    </article>
    <footer>© Changyu Lee <a href="../../index.html#projects">All projects ↑</a></footer>
  </main>
</body>
</html>
"""


def _markdown_to_basic_html(md: str) -> str:
    """Minimal safe Markdown-to-HTML converter for generated project pages."""
    out: list[str] = []
    in_code = False
    in_ul = False
    for raw in md.splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if in_code:
                out.append("</code></pre>")
                in_code = False
            else:
                out.append("<pre><code>")
                in_code = True
            continue
        if in_code:
            out.append(html_lib.escape(line))
            continue
        if line.startswith("- "):
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{_inline_md_html(line[2:])}</li>")
            continue
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if not line:
            continue
        if line.startswith("### "):
            out.append(f"<h3>{_inline_md_html(line[4:])}</h3>")
        elif line.startswith("## "):
            out.append(f"<h2>{_inline_md_html(line[3:])}</h2>")
        elif line.startswith("# "):
            out.append(f"<h2>{_inline_md_html(line[2:])}</h2>")
        elif line == "---":
            out.append("<hr>")
        elif line.startswith("!["):
            m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", line)
            if m:
                alt = html_lib.escape(m.group(1), quote=True)
                src = html_lib.escape(m.group(2), quote=True)
                out.append(f'<p><img loading="lazy" src="{src}" alt="{alt}"></p>')
        elif line.startswith("<video "):
            out.append(line)
        else:
            out.append(f"<p>{_inline_md_html(line)}</p>")
    if in_ul:
        out.append("</ul>")
    if in_code:
        out.append("</code></pre>")
    return "\n        ".join(out)


def _inline_md_html(text: str) -> str:
    escaped = html_lib.escape(text)
    escaped = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+|[^)\s]+)\)", r'<a href="\2">\1</a>', escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return escaped


def cleanup_removed_project_dir(slug: str) -> bool:
    """Remove a synced project folder safely when deleted or skipped in Notion."""
    if not slug or slug in MANUAL_PROJECT_SLUGS or Path(slug).name != slug or slug in (".", ".."):
        return False
    proj_dir = PROJECTS_DIR / slug
    if not proj_dir.exists() or not proj_dir.is_dir() or proj_dir.is_symlink():
        return False
    if proj_dir.resolve().parent != PROJECTS_DIR.resolve():
        return False
    detail_path = proj_dir / "index.html"
    if detail_path.is_file() and GENERATED_MARKER not in detail_path.read_text(encoding="utf-8", errors="ignore"):
        print(f"  Preserving custom project page at projects/{slug}/index.html; skipping folder removal.")
        return False
    shutil.rmtree(proj_dir)
    print(f"  Removed deleted Notion project folder: projects/{slug}")
    return True


def sync_projects(client: NotionClient, projects_db_id: str) -> None:
    if not projects_db_id:
        print("NOTION_PROJECTS_DB_ID not set; skipping projects sync.")
        return

    existing_list: list[dict[str, Any]] = []
    if PROJECTS_JSON.is_file():
        existing_list = json.loads(PROJECTS_JSON.read_text(encoding="utf-8"))
    existing_by_slug = {row.get("slug"): row for row in existing_list if row.get("slug")}

    print(f"Querying Notion Projects DB: {projects_db_id}")
    pages = client.query_database(projects_db_id)
    print(f"Found {len(pages)} project page(s).")

    matched_slugs: set[str] = set()
    synced_items: list[tuple[tuple[float, int, str], dict[str, Any]]] = []

    for page in pages:
        page_id_norm = normalize_id(page.get("id", ""))
        props = page.get("properties") or {}
        title_prop = find_prop(props, "Name", "Title")
        title = prop_plain_text(title_prop)
        if not title:
            continue

        status = prop_plain_text(find_prop(props, "Status")).lower()
        if status and status in SKIP_PROJECT_STATUSES:
            print(f"  Skipping [{status}] project: {title}")
            continue

        raw_slug = prop_plain_text(find_prop(props, "Slug"))
        slug = slugify(raw_slug) if raw_slug else KNOWN_PROJECT_SLUGS.get(page_id_norm) or slugify(title)
        matched_slugs.add(slug)
        prev = existing_by_slug.get(slug, {})

        year = prop_plain_text(find_prop(props, "Year")) or str(prev.get("year") or "")
        award = prop_plain_text(find_prop(props, "Award")) or str(prev.get("award") or "")
        tags_prop = find_prop(props, "Tags", "Tag", "태그")
        if tags_prop is not None:
            raw_tags = prop_multi_select(tags_prop)
            tier_from_tags, tags = extract_tier_from_tags(raw_tags)
        else:
            tier_from_tags = ""
            tags = list(prev.get("tags") or [])
        tier_from_prop = parse_tier_value(
            prop_plain_text(find_prop(props, "Tier", "Importance", "Priority", "중요도"))
        )
        tier = tier_from_prop or tier_from_tags or parse_tier_value(str(prev.get("tier") or ""))
        notion_order = prop_number(find_prop(props, "Order"))
        prev_order = prev.get("order")
        order = (
            notion_order
            if notion_order is not None
            else (
                float(prev_order)
                if isinstance(prev_order, (int, float)) and not isinstance(prev_order, bool)
                else None
            )
        )
        want_detail = prop_checkbox(find_prop(props, "Detail Page", "Detail"))

        blocks = client.get_block_children(page["id"], recursive=True)

        # Extract URLs from optional DB properties, title inline link, and body blocks.
        urls: dict[str, str] = {}
        for field, aliases in [
            ("code", ("Code URL", "Code", "GitHub")),
            ("site", ("Live Site URL", "Site URL", "Site", "URL")),
            ("video", ("Video URL", "Video")),
            ("article", ("Article URL", "Article", "Press")),
        ]:
            val = prop_plain_text(find_prop(props, *aliases))
            if val.startswith("https://"):
                urls[field] = val
            elif prev.get(field):
                urls[field] = prev[field]

        # Check title inline link
        for span in ((title_prop or {}).get("title") or []):
            link_url = ((span.get("text") or {}).get("link") or {}).get("url")
            if link_url and link_url.startswith("https://"):
                urls.setdefault(classify_url(link_url), link_url)

        # Walk blocks for external links and images
        image_urls: list[str] = []
        first_para = ""
        for blk in walk_blocks(blocks):
            btype = blk.get("type")
            data = blk.get(btype) or {}
            if btype == "image":
                u = file_obj_url(data)
                if u:
                    image_urls.append(u)
            elif btype in ("bookmark", "link_preview"):
                u = (data.get("url") or "").strip()
                if u.startswith("https://"):
                    urls.setdefault(classify_url(u), u)
            elif btype == "video" and data.get("type") == "external":
                u = file_obj_url(data)
                if u.startswith("https://"):
                    urls.setdefault("video", u)
            elif btype in ("paragraph", "bulleted_list_item", "heading_2") and not first_para:
                txt = rich_text_to_plain(data.get("rich_text")).strip()
                if txt and "korean" not in txt.lower() and txt != "Videos ::":
                    first_para = txt

        # Download images locally into projects/<slug>/media/
        media_dir = PROJECTS_DIR / slug / "media"
        cover_url = file_obj_url(page.get("cover"))
        ordered_imgs = ([cover_url] if cover_url else []) + image_urls
        for idx, img_url in enumerate(ordered_imgs):
            ext = guess_ext(img_url, ".png")
            if idx == 0:
                fname = f"cover{ext}"
            else:
                existing_named = sorted(media_dir.glob(f"{idx + 1:02d}-*{ext}")) if media_dir.is_dir() else []
                fname = existing_named[0].name if existing_named else f"{idx + 1:02d}{ext}"
            download_file(img_url, media_dir / fname)

        question = prop_plain_text(find_prop(props, "Question", "Research Question")) or (prev.get("question") or "")
        stack_prop = find_prop(props, "Stack", "Tech Stack", "기술", "기술스택")
        stack = prop_multi_select(stack_prop) if stack_prop is not None else []
        if not stack:
            stack = list(prev.get("stack") or [])
        summary = prop_plain_text(find_prop(props, "Summary"))
        if not summary:
            summary = prev.get("summary") or ""
        if not summary and slug not in existing_by_slug and first_para:
            summary = first_para

        entry: dict[str, Any] = {
            "slug": slug,
            "title": prev.get("title") or title,
        }
        if prev.get("short_title"):
            entry["short_title"] = prev["short_title"]
        if tier in VALID_TIERS:
            entry["tier"] = tier
        if order is not None:
            entry["order"] = int(order) if order.is_integer() else order
        if question:
            entry["question"] = question
        if year:
            entry["year"] = year
        if award:
            entry["award"] = award
        if tags:
            entry["tags"] = tags
        entry["summary"] = summary
        if stack:
            entry["stack"] = stack
        if prev.get("alt"):
            entry["alt"] = prev["alt"]
        for field in ("page", "site", "video", "code", "article"):
            val = urls.get(field) or prev.get(field) or ""
            if val:
                entry[field] = val

        # Render optional detail page only if explicitly requested and safe to overwrite.
        detail_path = PROJECTS_DIR / slug / "index.html"
        if want_detail:
            if not detail_path.exists() or GENERATED_MARKER in detail_path.read_text(encoding="utf-8", errors="ignore"):
                detail_path.parent.mkdir(parents=True, exist_ok=True)
                detail_path.write_text(render_project_detail_html(entry, blocks, slug), encoding="utf-8")
                print(f"  Generated detail page: projects/{slug}/index.html")

        year_num = int(m.group(0)) if (m := re.search(r"\b(19|20)\d{2}\b", year or title)) else 0
        effective_order = order if order is not None else 100.0
        sort_key = (effective_order, -year_num, slug)
        synced_items.append((sort_key, entry))

    manual_entries = [
        row
        for row in existing_list
        if row.get("slug") not in matched_slugs
        and (row.get("manual") or row.get("slug") in MANUAL_PROJECT_SLUGS)
    ]
    # Keep manual order, then synced sorted by order (unordered default 100.0), year desc, slug asc.
    synced_items.sort(key=lambda pair: pair[0])
    final_list = manual_entries + [pair[1] for pair in synced_items]

    kept_slugs = {row.get("slug") for row in final_list if row.get("slug")}
    for old_slug in existing_by_slug:
        if old_slug not in kept_slugs:
            cleanup_removed_project_dir(old_slug)

    PROJECTS_JSON.write_text(json.dumps(final_list, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Updated {PROJECTS_JSON} with {len(final_list)} project(s).")


def sync_writing(client: NotionClient, writing_db_id: str) -> None:
    if not writing_db_id:
        print("NOTION_WRITING_DB_ID not set; skipping writing sync.")
        return

    print(f"Querying Notion Writing DB: {writing_db_id}")
    pages = client.query_database(writing_db_id)
    print(f"Found {len(pages)} writing page(s).")
    POSTS_DIR.mkdir(parents=True, exist_ok=True)

    published_count = 0
    for page in pages:
        props = page.get("properties") or {}
        title = prop_plain_text(find_prop(props, "Name", "Title"))
        if not title:
            continue
        status = prop_plain_text(find_prop(props, "Status")).lower()
        if status not in PUBLISH_WRITING_STATUSES:
            continue

        raw_date = prop_plain_text(find_prop(props, "Date", "Published at")) or (page.get("created_time") or "")[:10]
        date = raw_date[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", raw_date) else "2026-01-01"
        raw_slug = prop_plain_text(find_prop(props, "Slug"))
        short_id = normalize_id(page.get("id", ""))[:8]
        slug = slugify(raw_slug or title, fallback=short_id)
        tags = prop_multi_select(find_prop(props, "Tags"))
        summary = prop_plain_text(find_prop(props, "Summary", "AI summary"))

        blocks = client.get_block_children(page["id"], recursive=True)
        media_dir = POSTS_ASSETS_DIR / slug
        body_md = blocks_to_markdown(
            blocks,
            media_dir=media_dir,
            media_url_prefix=f"assets/posts/{slug}",
        )

        tags_line = "[" + ", ".join(tags) + "]" if tags else "[]"
        frontmatter = "\n".join(
            [
                "---",
                f"title: {yaml_quote(title)}",
                f"date: {date}",
                f"tags: {tags_line}",
                f"summary: {yaml_quote(summary)}",
                "---",
                "",
            ]
        )
        out_file = POSTS_DIR / f"{date}-{slug}.md"
        out_file.write_text(frontmatter + body_md + "\n", encoding="utf-8")
        published_count += 1
        print(f"  Synced post: {out_file.relative_to(ROOT)}")

    print(f"Synced {published_count} published writing post(s).")


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync cksrblee.github.io from Notion Hub.")
    parser.add_argument(
        "--allow-missing-token",
        action="store_true",
        help="Exit 0 gracefully when NOTION_TOKEN is unset.",
    )
    args = parser.parse_args()

    token = os.environ.get("NOTION_TOKEN", "").strip()
    if not token:
        msg = "NOTION_TOKEN is not set; skipping Notion sync."
        if args.allow_missing_token:
            print(msg)
            return 0
        print(msg, file=sys.stderr)
        return 1

    projects_db_id = os.environ.get("NOTION_PROJECTS_DB_ID", "").strip() or DEFAULT_PROJECTS_DB_ID
    writing_db_id = os.environ.get("NOTION_WRITING_DB_ID", "").strip() or DEFAULT_WRITING_DB_ID

    client = NotionClient(token)
    sync_projects(client, projects_db_id)
    sync_writing(client, writing_db_id)

    sys.path.insert(0, str(ROOT / "scripts"))
    import generate_posts_index

    generate_posts_index.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
