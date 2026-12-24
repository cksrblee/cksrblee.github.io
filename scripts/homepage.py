"""Render the two changing lists as static HTML in the Pages checkout."""
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent.parent


def link_to(value):
    value = (value or "").strip()
    url = urlsplit(value)
    if (url.scheme and url.scheme != "https") or (not url.scheme and url.netloc):
        raise ValueError("Use an HTTPS link or a relative path in projects.json")
    return escape(value, quote=True)


IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".svg"}
VIDEOS = {".mp4", ".webm"}


def discover_projects():
    """Respect editorial order, then add new project folders automatically."""
    entries = json.loads((ROOT / "projects.json").read_text(encoding="utf-8"))
    folders = ROOT / "projects"
    known = {row["slug"] for row in entries if row.get("slug")}
    for path in sorted(folders.glob("*")):
        if (path.is_dir() and not path.is_symlink() and path.name not in known
                and not path.name.startswith((".", "_"))):
            label = re.sub(r"[-_]+", " ", path.name).strip()
            entries.append({"slug": path.name, "title": label[:1].upper() + label[1:]})

    for row in entries:
        slug = row.get("slug")
        if slug:
            if Path(slug).name != slug or slug in (".", ".."):
                raise ValueError("Use a single directory name as the project slug")
            path = folders / slug
            media = path / "media"
            if not row.get("page") and (path / "index.html").is_file():
                row["page"] = f"projects/{quote(slug, safe='')}/"
            files = [f for f in media.glob("*") if f.is_file() and not f.is_symlink()
                     and not f.name.startswith(".")]
            for key, extensions, primary in [("images", IMAGES, "cover"), ("clips", VIDEOS, "demo")]:
                matching = [f for f in files if f.suffix.lower() in extensions]
                matching.sort(key=lambda f: (f.stem.lower() != primary, f.name.casefold(), f.name))
                row[key] = [quote(f.relative_to(ROOT).as_posix()) for f in matching]
        tier = (row.get("tier") or "standard").strip().lower()
        if tier == "compact" or any(row.get(k) for k in ("page", "site", "article", "code", "video", "images", "clips")):
            yield row


def compact_project(item):
    display_title = escape(str(item.get("short_title") or item["title"]).strip())
    full_title = escape(item["title"])
    summary = escape(str(item.get("summary") or "").strip())
    page, site, video, code, article = [link_to(item.get(field)) for field in ("page", "site", "video", "code", "article")]
    images = [link_to(x) for x in item.get("images", [])]
    clips = [link_to(x) for x in item.get("clips", [])]
    if video and urlsplit(video).path.lower().endswith(tuple(VIDEOS)):
        clips = [video] + [x for x in clips if x != video]
    cover = images[0] if images else ""
    video = video or (clips[0] if clips else "")
    destination = page or site or video or code or article or cover
    year = escape(str(item.get("year") or "").strip())
    award = escape(str(item.get("award") or "").strip())
    tags = [escape(str(t).strip()) for t in (item.get("tags") or []) if str(t).strip()]

    output = [
        '<article class="project project--compact">',
        '  <div class="project-body">',
    ]
    meta_parts = []
    if year:
        meta_parts.append(f'<span class="project-year">{year}</span>')
    if award:
        meta_parts.append(f'<span class="project-award">{award}</span>')
    meta_parts.extend(f'<span class="project-tag">{tag}</span>' for tag in tags)
    if meta_parts:
        output.append('    <div class="project-meta">' + "".join(meta_parts) + "</div>")
    if destination:
        title_attr = f' title="{full_title}"' if display_title != full_title else ""
        output.append(f'    <h3><a href="{destination}"{title_attr}>{display_title}</a></h3>')
    else:
        output.append(f"    <h3>{display_title}</h3>")
    if summary:
        output.append(f"    <p>{summary}</p>")
    stack = [escape(str(s).strip()) for s in (item.get("stack") or []) if str(s).strip()]
    if stack:
        output.append('    <div class="project-stack" aria-label="Tech stack">' + "".join(f"<span>{s}</span>" for s in stack) + "</div>")
    ext_links = [f'<a href="{href}">{label}</a>' for href, label in (
        (page, "Project page"), (site, "Live site"), (video, "Video"), (code, "Code"), (article, "Article")) if href and href != destination]
    if ext_links:
        output.append('    <div class="links">' + "".join(ext_links) + "</div>")
    output.extend([
        "  </div>",
        "</article>",
    ])
    return "\n".join(output)


def mini_project(item):
    display_title = escape(str(item.get("short_title") or item["title"]).strip())
    full_title = escape(item["title"])
    page, site, video, code, article = [link_to(item.get(field)) for field in ("page", "site", "video", "code", "article")]
    images = [link_to(x) for x in item.get("images", [])]
    clips = [link_to(x) for x in item.get("clips", [])]
    if video and urlsplit(video).path.lower().endswith(tuple(VIDEOS)):
        clips = [video] + [x for x in clips if x != video]
    cover = images[0] if images else ""
    video = video or (clips[0] if clips else "")
    destination = page or site or video or code or article or cover
    year = escape(str(item.get("year") or "").strip())
    tags = [escape(str(t).strip()) for t in (item.get("tags") or []) if str(t).strip()]
    meta = year or (tags[0] if tags else "")

    inner = f'<span class="project-mini-title">{display_title}</span>'
    if meta:
        inner += f'<span class="project-mini-meta">{meta}</span>'
    if destination:
        return f'<a class="project-mini" href="{destination}" title="{full_title}">{inner}</a>'
    return f'<div class="project-mini" title="{full_title}">{inner}</div>'


def project(item, tier="standard"):
    title = escape(item["title"])
    summary = escape(item.get("summary", ""))
    page, site, video, code, article = [link_to(item.get(field)) for field in ("page", "site", "video", "code", "article")]
    images = [link_to(x) for x in item.get("images", [])]
    clips = [link_to(x) for x in item.get("clips", [])]
    if video and urlsplit(video).path.lower().endswith(tuple(VIDEOS)):
        clips = [video] + [x for x in clips if x != video]
    cover = images[0] if images else ""
    ambient_clip = next((c for c in clips if Path(urlsplit(c).path).stem.lower() == "cover"), "")
    other_clips = [c for c in clips if c != ambient_clip]
    is_gif_cover = bool(cover) and urlsplit(cover).path.lower().endswith(".gif")
    video = video or (other_clips[0] if other_clips else "") or ambient_clip
    destination = page or site or video or code or article or cover
    if not destination:
        raise ValueError(f"Add a page, image, video or code link for {title}")
    classes = f"project project--{tier}"
    if other_clips or ambient_clip or is_gif_cover:
        classes += " project--motion"
    output = [f'<article class="{classes}">']

    def image_tag(index, thumb=False):
        src = images[index]
        alt = escape(item["alt"]) if index == 0 and item.get("alt") else f"{title} preview {index+1}"
        href = destination if thumb else src
        if thumb and is_gif_cover and index == 0:
            badge = '<span class="project-thumb-badge" aria-hidden="true">Watch demo</span>' if video else ""
            return (f'<a class="project-thumb project-thumb--motion" href="{href}"><img decoding="async" '
                    f'src="{src}" alt="{alt}">{badge}</a>')
        cls = "project-thumb" if thumb else "project-image"
        return (f'<a class="{cls}" href="{href}"><img loading="lazy" decoding="async" '
                f'src="{src}" alt="{alt}"></a>')

    def player(index):
        poster = f' poster="{cover}"' if not index and cover else ""
        preload = "none" if poster or index else "metadata"
        return (f'<video controls preload="{preload}" playsinline aria-label="{title} demo {index+1}" '
                f'src="{other_clips[index]}"{poster}></video>')

    if other_clips:
        output.append(f'  <div class="project-thumb project-thumb--video">{player(0)}</div>')
    elif ambient_clip:
        badge = '<span class="project-thumb-badge" aria-hidden="true">Watch demo</span>' if video and video != ambient_clip else ""
        poster_attr = f' poster="{cover}"' if cover else ""
        output.append(
            f'  <a class="project-thumb project-thumb--motion" href="{destination}">'
            f'<video autoplay loop muted playsinline preload="metadata" data-ambient{poster_attr} '
            f'aria-label="{title} preview"><source src="{ambient_clip}" type="video/mp4"></video>'
            f'{badge}</a>'
        )
    elif cover:
        output.append("  " + image_tag(0, thumb=True))
    else:
        output.append(f'  <a class="project-thumb project-thumb--placeholder" href="{destination}" aria-hidden="true" tabindex="-1"><span>{title}</span></a>')

    output.append('  <div class="project-body">')
    year = escape(str(item.get("year") or "").strip())
    award = escape(str(item.get("award") or "").strip())
    tags = [escape(str(t).strip()) for t in (item.get("tags") or []) if str(t).strip()]
    meta_parts = []
    if year:
        meta_parts.append(f'<span class="project-year">{year}</span>')
    if award:
        meta_parts.append(f'<span class="project-award">{award}</span>')
    meta_parts.extend(f'<span class="project-tag">{tag}</span>' for tag in tags)
    if meta_parts:
        output.append('    <div class="project-meta">' + "".join(meta_parts) + "</div>")
    question = escape(str(item.get("question") or "").strip())
    if question:
        output.append(f'    <p class="rq-pill">{question}</p>')
    output.append(f'    <h3><a href="{destination}">{title}</a></h3>')
    if summary:
        output.append(f"    <p>{summary}</p>")
    stack = [escape(str(s).strip()) for s in (item.get("stack") or []) if str(s).strip()]
    if stack:
        output.append('    <div class="project-stack" aria-label="Tech stack">' + "".join(f"<span>{s}</span>" for s in stack) + "</div>")
    if len(images) > 1 or len(other_clips) > 1:
        output.append('    <details class="media-more"><summary>More media</summary>')
        output.extend("      " + image_tag(i) for i in range(1, len(images)))
        output.extend("      " + player(i) for i in range(1, len(other_clips)))
        output.append("    </details>")
    links = [f'<a href="{href}">{label}</a>' for href, label in (
        (page, "Project page"), (site, "Live site"), (video, "Video"), (cover if other_clips else "", "Image"), (code, "Code"), (article, "Article")) if href]
    if links:
        output.append('    <div class="links">' + "".join(links) + "</div>")
    output.append("  </div>")
    output.append("</article>")
    return "\n".join(output)


def article(item):
    date = item.get("date", "")
    date_label = ""
    if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])(-\d{2})?", date):
        month = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()[int(date[5:7]) - 1]
        date_label = f'<time datetime="{date}">{month} {date[:4]}</time>'
    url = "post.html?slug=" + quote(item["slug"], safe="")
    return f'<a class="blog-post-row" href="{url}"><span>{escape(item["title"])}</span>{date_label}</a>'


def generate_homepage(posts):
    path = ROOT / "index.html"
    html = path.read_text(encoding="utf-8")
    buckets = {"featured": [], "standard": [], "mini": [], "compact": []}
    for row in discover_projects():
        tier = (row.get("tier") or "standard").strip().lower()
        if tier not in buckets:
            tier = "standard"
        buckets[tier].append(row)

    project_blocks = []
    # Featured, standard and compact cards share one auto-flowing (masonry)
    # grid so cards pack naturally instead of breaking into rigid tier rows.
    cards = [project(row, "featured") for row in buckets["featured"]]
    cards += [project(row, "standard") for row in buckets["standard"]]
    cards += [compact_project(row) for row in buckets["compact"]]
    if cards:
        cls = "project-grid project-grid--cards" + (" project-grid--single" if len(cards) == 1 else "")
        lines = [f'<div class="{cls}">']
        for card in cards:
            lines.extend("  " + ln for ln in card.splitlines())
        lines.append("</div>")
        project_blocks.append("\n".join(lines))
    if buckets["mini"]:
        lines = ['<div class="project-grid project-grid--mini">']
        lines.extend("  " + mini_project(row) for row in buckets["mini"])
        lines.append("</div>")
        project_blocks.append("\n".join(lines))

    for start_id, end_label, entries in [
        ("projectList", "projects", project_blocks),
        ("blogPostList", "writing", [article(row) for row in posts]),
    ]:
        start = f'<div id="{start_id}">'
        end = f'        </div>\n        <!-- end {end_label} -->'
        i = html.index(start) + len(start)
        j = html.index(end, i)
        lines = "\n".join("          " + line for entry in entries for line in entry.splitlines())
        html = html[:i] + "\n" + lines + "\n" + html[j:]
    path.write_text(html, encoding="utf-8")
