# Changyu Lee · [Personal site](https://cksrblee.github.io/)

## Upload project media

1. Open the [SituGraph media folder](https://github.com/cksrblee/cksrblee.github.io/tree/main/projects/situgraph/media) or the [AeroLoop media folder](https://github.com/cksrblee/cksrblee.github.io/tree/main/projects/aeroloop/media).
2. Choose **Add file → Upload files**. Drop in public images or short video demos. Keep the files directly in this folder.
3. Commit to `main`. When [Deploy GitHub Pages](https://github.com/cksrblee/cksrblee.github.io/actions/workflows/deploy-pages.yml) finishes, refresh [Selected projects](https://cksrblee.github.io/#projects).

No HTML or JSON changes are needed to add files. All files in this repository are public.

- Upload JPG, JPEG, PNG, WebP, GIF or AVIF for an image. An image opens at full size when clicked.
- MP4 and WebM files get an inline player. The first image is the first video's poster. Include captions or a transcript for narrated demos.
- Files are sorted by name. Use `cover.jpg` or `demo.mp4` to pick the featured files. Other supported extensions work with the same names. Additional files appear under **More images and videos**.
- Replace a file by uploading a new version under the same name. To change the profile photo, replace `assets/images/profile.jpg` with a JPEG. The portrait crops around the center.

## Add a project

Create `projects/my-project/media/` with an image or video, or upload a project page at `projects/my-project/index.html`. Either is enough to add a new item with its title derived from the folder name. Store layout images and icons outside the media folder.

For a custom title, caption, repository, or external URL, add a matching entry to [projects.json](projects.json). The slug must match the folder name. Listed projects appear first in file order. The site detects local project pages and media automatically. An explicit page or video URL takes precedence.

```json
{
  "slug": "my-project",
  "title": "My Project",
  "summary": "One sentence about what I built.",
  "alt": "A short description of the cover image.",
  "page": "",
  "video": "",
  "code": ""
}
```

Use the video field for a YouTube or Vimeo URL. Use the page field for an external project page. Use [SituGraph](projects/situgraph/index.html) as a local layout example.

The existing Pages workflow runs `scripts/generate_posts_index.py` on each push to main. The generated lists in index.html reflect the most recent build. Other homepage sections live directly in index.html. Colors and layout live in [style.css](assets/css/style.css).

## Add a post

Create posts/YYYY-MM-DD-my-note.md. Keep existing filenames stable to preserve shared post links.

```markdown
---
title: My note
date: 2026-12-14
tags: [ai, xr]
summary: A short summary.
---

Post text goes here.
```

## Local preview

```sh
python3 -B scripts/generate_posts_index.py
python3 -m http.server 8000
```

Open [localhost](http://localhost:8000/) and rerun the first command after changing projects or posts.
