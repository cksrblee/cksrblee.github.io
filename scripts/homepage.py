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
        if any(row.get(k) for k in ("page", "code", "video", "images", "clips")):
            yield row


def project(item):
    title = escape(item["title"])
    summary = escape(item.get("summary", ""))
    page, video, code = [link_to(item.get(field)) for field in ("page", "video", "code")]
    images = [link_to(x) for x in item.get("images", [])]
    clips = [link_to(x) for x in item.get("clips", [])]
    if video and urlsplit(video).path.lower().endswith(tuple(VIDEOS)):
        clips = [video] + [x for x in clips if x != video]
    cover = images[0] if images else ""
    video = video or (clips[0] if clips else "")
    destination = page or video or code or cover
    if not destination:
        raise ValueError(f"Add a page, image, video or code link for {title}")
    output = ['<article class="project">']

    def image_tag(index, thumb=False):
        src = images[index]
        alt = escape(item["alt"]) if index == 0 and item.get("alt") else f"{title} preview {index+1}"
        cls = "project-thumb" if thumb else "project-image"
        href = destination if thumb else src
        return (f'<a class="{cls}" href="{href}"><img loading="lazy" decoding="async" '
                f'src="{src}" alt="{alt}"></a>')

    def player(index):
        poster = f' poster="{cover}"' if not index and cover else ""
        preload = "none" if poster or index else "metadata"
        return (f'<video controls preload="{preload}" playsinline aria-label="{title} demo {index+1}" '
                f'src="{clips[index]}"{poster}></video>')

    if clips:
        output.append(f'  <div class="project-thumb project-thumb--video">{player(0)}</div>')
    elif cover:
        output.append("  " + image_tag(0, thumb=True))
    else:
        output.append(f'  <a class="project-thumb project-thumb--placeholder" href="{destination}" aria-hidden="true" tabindex="-1"><span>{title}</span></a>')

    output.append('  <div class="project-body">')
    output.append(f'    <h3><a href="{destination}">{title}</a></h3>')
    if summary:
        output.append(f"    <p>{summary}</p>")
    if len(images) > 1 or len(clips) > 1:
        output.append('    <details class="media-more"><summary>More images and videos</summary>')
        output.extend("      " + image_tag(i) for i in range(1, len(images)))
        output.extend("      " + player(i) for i in range(1, len(clips)))
        output.append("    </details>")
    links = [f'<a href="{href}">{label}</a>' for href, label in (
        (page, "Project page"), (video, "Video"), (cover if clips else "", "Image"), (code, "Code")) if href]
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
    projects = discover_projects()
    for start_id, end_label, entries in [
        ("projectList", "projects", [project(row) for row in projects]),
        ("blogPostList", "writing", [article(row) for row in posts]),
    ]:
        start = f'<div id="{start_id}">'
        end = f'        </div>\n        <!-- end {end_label} -->'
        i = html.index(start) + len(start)
        j = html.index(end, i)
        lines = "\n".join("          " + line for entry in entries for line in entry.splitlines())
        html = html[:i] + "\n" + lines + "\n" + html[j:]
    path.write_text(html, encoding="utf-8")
