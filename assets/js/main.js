(() => {
  'use strict';

  function initNavigation() {
    const links = Array.from(document.querySelectorAll('.nav a'));
    if (!links.length) return;
    const sections = links.map(link => document.getElementById(link.hash.slice(1)));
    const setCurrent = () => {
      let current = 0;
      sections.forEach((section, index) => {
        if (section.getBoundingClientRect().top < 150) current = index;
      });
      if (Math.ceil(window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 2) {
        current = sections.length - 1;
      }
      links.forEach((link, i) => {
        if (i === current) link.setAttribute('aria-current', 'location');
        else link.removeAttribute('aria-current');
      });
    };
    const openDetail = () => {
      const item = document.getElementById(location.hash.slice(1));
      if (item?.matches('details')) item.open = true;
      setCurrent();
    };
    window.addEventListener('hashchange', openDetail);
    window.addEventListener('scroll', setCurrent, {passive: true});
    window.addEventListener('resize', setCurrent);
    openDetail();
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function parseFrontmatter(text) {
    var match = text.match(/^---\s*\r?\n([\s\S]*?)\r?\n---\s*\r?\n?([\s\S]*)$/);
    var meta = {};
    var body = text;
    if (match) {
      var raw = match[1];
      body = match[2];
      raw.split(/\r?\n/).forEach(function (line) {
        var idx = line.indexOf(":");
        if (idx === -1) return;
        var k = line.slice(0, idx).trim();
        var v = line.slice(idx + 1).trim();
        if (v.startsWith("[") && v.endsWith("]")) {
          meta[k] = v
            .slice(1, -1)
            .split(",")
            .map(function (s) {
              return s.trim().replace(/^['"]|['"]$/g, "");
            })
            .filter(Boolean);
        } else {
          meta[k] = v.replace(/^['"]|['"]$/g, "");
        }
      });
    }
    return { meta: meta, body: body };
  }

  function initPostReader() {
    var contentEl = document.getElementById("postContent");
    var titleEl = document.getElementById("postTitle");
    var metaEl = document.getElementById("postMeta");
    var tagsEl = document.getElementById("postTags");
    var pagerEl = document.getElementById("postPager");
    if (!contentEl || !titleEl) return;

    var params = new URLSearchParams(window.location.search);
    var slug = params.get("slug");

    fetch("posts/posts.json")
      .then(function (res) {
        if (!res.ok) throw new Error("Failed to load posts index");
        return res.json();
      })
      .then(function (posts) {
        if (!Array.isArray(posts) || posts.length === 0) {
          throw new Error("No posts found");
        }
        var idx = slug
          ? posts.findIndex(function (p) {
              return p.slug === slug;
            })
          : 0;
        if (idx === -1) idx = 0;
        var post = posts[idx];

        return fetch(post.file)
          .then(function (r) {
            if (!r.ok) throw new Error("Post markdown not found");
            return r.text();
          })
          .then(function (mdRaw) {
            var parsed = parseFrontmatter(mdRaw);
            var title = parsed.meta.title || post.title;
            var date = parsed.meta.date || post.date;
            var tags = parsed.meta.tags || post.tags || [];

            document.title = title + " | Changyu Lee";
            titleEl.textContent = title;
            if (metaEl) {
              var parts = [];
              if (date) parts.push(date);
              if (post.readTime) parts.push(post.readTime);
              metaEl.textContent = parts.join(" · ");
            }
            if (tagsEl) {
              tagsEl.innerHTML = tags
                .map(function (t) {
                  return '<span class="blog-tag">#' + escapeHtml(t) + "</span>";
                })
                .join("");
            }

            if (window.marked && typeof window.marked.parse === "function") {
              contentEl.innerHTML = window.marked.parse(parsed.body);
            } else {
              contentEl.innerHTML = "<pre>" + escapeHtml(parsed.body) + "</pre>";
            }

            if (pagerEl) {
              var links = [];
              if (idx > 0) {
                var newer = posts[idx - 1];
                links.push(
                  '<a class="post-pager-link" href="post.html?slug=' +
                    encodeURIComponent(newer.slug) +
                    '"><span>← Newer Post</span><strong>' +
                    escapeHtml(newer.title) +
                    "</strong></a>"
                );
              }
              if (idx < posts.length - 1) {
                var older = posts[idx + 1];
                links.push(
                  '<a class="post-pager-link" href="post.html?slug=' +
                    encodeURIComponent(older.slug) +
                    '"><span>Older Post →</span><strong>' +
                    escapeHtml(older.title) +
                    "</strong></a>"
                );
              }
              pagerEl.innerHTML = links.join("");
            }
          });
      })
      .catch(function () {
        titleEl.textContent = "Post not found";
        if (metaEl) metaEl.textContent = "";
        contentEl.innerHTML = '<p>Could not load this post. <a href="index.html#blog">Return to Blog</a></p>';
      });
  }

  initNavigation();
  initPostReader();
})();
