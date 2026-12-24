(() => {
  'use strict';

  function initNavigation() {
    const nav = document.querySelector('.nav');
    if (!nav) return;
    const links = Array.from(nav.querySelectorAll('a'));
    if (!links.length) return;
    const sections = links.map(link => document.getElementById(link.hash.slice(1)));
    const prefersReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const indicator = document.createElement('span');
    indicator.className = 'nav-indicator';
    indicator.setAttribute('aria-hidden', 'true');
    nav.prepend(indicator);
    nav.classList.add('has-indicator');

    let activeIndex = -1;
    let wheelLockUntil = 0;
    let wheelAccum = 0;
    let wheelResetTimer = 0;
    let lastWheelSwitch = 0;
    let scrubTimer = 0;
    let scrollRaf = 0;

    const moveIndicator = (index, immediate) => {
      const link = links[index];
      if (!link) return;
      const left = link.offsetLeft;
      const width = link.offsetWidth;
      if (immediate) {
        const prev = indicator.style.transition;
        indicator.style.transition = 'none';
        indicator.style.width = `${width}px`;
        indicator.style.transform = `translate3d(${left}px, 0, 0)`;
        indicator.style.opacity = '1';
        indicator.getBoundingClientRect();
        indicator.style.transition = prev;
      } else {
        indicator.style.width = `${width}px`;
        indicator.style.transform = `translate3d(${left}px, 0, 0)`;
        indicator.style.opacity = '1';
      }
      if (nav.scrollWidth > nav.clientWidth + 4) {
        const targetLeft = Math.max(0, left - (nav.clientWidth - width) / 2);
        nav.scrollTo({left: targetLeft, behavior: immediate || prefersReducedMotion ? 'auto' : 'smooth'});
      }
    };

    const applyActive = (index, immediate) => {
      if (!immediate && index === activeIndex) return;
      activeIndex = index;
      links.forEach((link, i) => {
        if (i === index) link.setAttribute('aria-current', 'location');
        else link.removeAttribute('aria-current');
      });
      moveIndicator(index, immediate);
    };

    const setCurrent = (immediate) => {
      if (Date.now() < wheelLockUntil) return;
      let current = 0;
      sections.forEach((section, index) => {
        if (section && section.getBoundingClientRect().top < 150) current = index;
      });
      if (Math.ceil(window.scrollY + window.innerHeight) >= document.documentElement.scrollHeight - 2) {
        current = sections.length - 1;
      }
      applyActive(current, immediate);
    };

    const openDetail = () => {
      const item = document.getElementById(location.hash.slice(1));
      if (item?.matches('details')) item.open = true;
      setCurrent(true);
    };

    links.forEach((link, index) => {
      link.addEventListener('click', (e) => {
        const target = sections[index];
        if (!target) return;
        e.preventDefault();
        wheelLockUntil = Date.now() + 520;
        applyActive(index, false);
        target.scrollIntoView({behavior: prefersReducedMotion ? 'auto' : 'smooth', block: 'start'});
        if (history.replaceState) history.replaceState(null, '', link.hash);
      });
    });

    nav.addEventListener('wheel', (e) => {
      const overflows = nav.scrollWidth > nav.clientWidth + 4;
      if (overflows && (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY))) {
        nav.scrollLeft += e.deltaX || e.deltaY;
        return;
      }
      const delta = Math.abs(e.deltaY) >= Math.abs(e.deltaX) ? e.deltaY : e.deltaX;
      if (!delta) return;
      const dir = delta > 0 ? 1 : -1;
      const next = Math.max(0, Math.min(links.length - 1, activeIndex + dir));
      if (next === activeIndex) return;

      e.preventDefault();
      if ((wheelAccum > 0 && delta < 0) || (wheelAccum < 0 && delta > 0)) {
        wheelAccum = 0;
      }
      wheelAccum += delta;
      clearTimeout(wheelResetTimer);
      wheelResetTimer = window.setTimeout(() => { wheelAccum = 0; }, 320);

      const now = Date.now();
      if (Math.abs(wheelAccum) < 24 || now - lastWheelSwitch < 240) return;
      wheelAccum = 0;
      lastWheelSwitch = now;
      wheelLockUntil = now + 520;

      nav.classList.add('is-scrubbing');
      clearTimeout(scrubTimer);
      scrubTimer = window.setTimeout(() => nav.classList.remove('is-scrubbing'), 280);

      applyActive(next, false);
      const target = sections[next];
      if (target) {
        target.scrollIntoView({behavior: prefersReducedMotion ? 'auto' : 'smooth', block: 'start'});
        if (history.replaceState) history.replaceState(null, '', links[next].hash);
      }
    }, {passive: false});

    window.addEventListener('hashchange', openDetail);
    window.addEventListener('scroll', () => {
      if (scrollRaf) return;
      scrollRaf = window.requestAnimationFrame(() => {
        scrollRaf = 0;
        setCurrent(false);
      });
    }, {passive: true});
    window.addEventListener('resize', () => moveIndicator(activeIndex, true));
    if (window.ResizeObserver) {
      const ro = new ResizeObserver(() => moveIndicator(activeIndex, true));
      ro.observe(nav);
    }
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(() => moveIndicator(activeIndex, true));
    }
    openDetail();
  }

  function initLiquidGlassGlow() {
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const panels = Array.from(document.querySelectorAll('.glass'));
    panels.forEach(panel => {
      let rafId = 0;
      let nextX = 0;
      let nextY = 0;
      panel.addEventListener('pointermove', (e) => {
        const rect = panel.getBoundingClientRect();
        nextX = e.clientX - rect.left;
        nextY = e.clientY - rect.top;
        if (rafId) return;
        rafId = window.requestAnimationFrame(() => {
          panel.style.setProperty('--mx', `${nextX}px`);
          panel.style.setProperty('--my', `${nextY}px`);
          rafId = 0;
        });
      }, {passive: true});
    });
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

            // Pull math out before Markdown parsing so marked does not mangle
            // it, and use Pandoc-style rules for inline $...$ (no space inside
            // the delimiters, closing $ not followed by a digit) so currency
            // such as "$4.2 billion ... $60 billion" is not rendered as italic math.
            var mathStore = [];
            var body = parsed.body
              .replace(/\$\$([\s\S]+?)\$\$/g, function (m, expr) {
                mathStore.push({ expr: expr, display: true });
                return "@@MATH" + (mathStore.length - 1) + "@@";
              })
              .replace(/(^|[^\\$])\$(?!\s)([^$\n]+?)(?<!\s)\$(?!\d)/g, function (m, pre, expr) {
                mathStore.push({ expr: expr, display: false });
                return pre + "@@MATH" + (mathStore.length - 1) + "@@";
              });
            var html;
            if (window.marked && typeof window.marked.parse === "function") {
              html = window.marked.parse(body);
            } else {
              html = "<pre>" + escapeHtml(body) + "</pre>";
            }
            contentEl.innerHTML = html.replace(/@@MATH(\d+)@@/g, function (m, i) {
              var item = mathStore[Number(i)];
              if (!item) return m;
              if (window.katex && typeof window.katex.renderToString === "function") {
                return window.katex.renderToString(item.expr, { displayMode: item.display, throwOnError: false });
              }
              var raw = item.display ? "$$" + item.expr + "$$" : "$" + item.expr + "$";
              return escapeHtml(raw);
            });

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

  function initAmbientVideos() {
    const videos = Array.from(document.querySelectorAll('video[data-ambient]'));
    if (!videos.length) return;
    const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduced) {
      videos.forEach(v => { v.removeAttribute('autoplay'); v.pause(); });
      return;
    }
    const visible = new Set();
    const sync = () => {
      videos.forEach(v => {
        if (!document.hidden && visible.has(v)) {
          const p = v.play();
          if (p && typeof p.catch === 'function') p.catch(() => {});
        } else if (!v.paused) {
          v.pause();
        }
      });
    };
    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach(entry => {
          if (entry.isIntersecting) visible.add(entry.target);
          else visible.delete(entry.target);
        });
        sync();
      }, {rootMargin: '120px 0px', threshold: 0.01});
      videos.forEach(v => io.observe(v));
      document.addEventListener('visibilitychange', sync);
    }
  }

  function initLiquidGlassRefraction() {
    const isChromium = /Chrome|Chromium|Edg/.test(navigator.userAgent) && !/Firefox/.test(navigator.userAgent);
    const hasBackdrop = window.CSS && CSS.supports && CSS.supports('backdrop-filter', 'blur(1px)');
    if (!isChromium || !hasBackdrop) return;

    const SVG_NS = 'http://www.w3.org/2000/svg';
    const XLINK_NS = 'http://www.w3.org/1999/xlink';

    const buildBevelMap = (width, height, radius, bevelPx) => {
      const w = Math.max(40, Math.round(width));
      const h = Math.max(24, Math.round(height));
      const scale = Math.min(1, 512 / Math.max(w, h));
      const cw = Math.max(32, Math.round(w * scale));
      const ch = Math.max(20, Math.round(h * scale));
      const r = Math.min(Math.max(2, radius * scale), cw / 2, ch / 2);
      const bevel = Math.max(2, bevelPx * scale);
      const canvas = document.createElement('canvas');
      canvas.width = cw;
      canvas.height = ch;
      const ctx = canvas.getContext('2d');
      if (!ctx) return '';
      const img = ctx.createImageData(cw, ch);
      const data = img.data;
      const hw = cw / 2;
      const hh = ch / 2;
      const ix = hw - r;
      const iy = hh - r;

      for (let y = 0; y < ch; y++) {
        const py = (y + 0.5) - hh;
        const ay = Math.abs(py) - iy;
        for (let x = 0; x < cw; x++) {
          const px = (x + 0.5) - hw;
          const ax = Math.abs(px) - ix;
          const idx = (y * cw + x) * 4;

          let dist;
          let gx;
          let gy;
          if (ax > 0 && ay > 0) {
            const len = Math.hypot(ax, ay);
            dist = r - len;
            gx = (ax / len) * (px < 0 ? -1 : 1);
            gy = (ay / len) * (py < 0 ? -1 : 1);
          } else if (ax > ay) {
            dist = r - ax;
            gx = px < 0 ? -1 : 1;
            gy = 0;
          } else {
            dist = r - ay;
            gx = 0;
            gy = py < 0 ? -1 : 1;
          }

          if (dist >= 0 && dist < bevel) {
            const t = 1 - dist / bevel;
            const mag = Math.pow(Math.sin(t * Math.PI * 0.5), 1.6);
            // Inward normal pulls nearby edge pixels cleanly to simulate a convex thick lens rim
            const nx = -gx;
            const ny = -gy;
            data[idx] = Math.max(0, Math.min(255, Math.round(128 + nx * mag * 127)));
            data[idx + 1] = Math.max(0, Math.min(255, Math.round(128 + ny * mag * 127)));
          } else {
            data[idx] = 128;
            data[idx + 1] = 128;
          }
          data[idx + 2] = 128;
          data[idx + 3] = 255;
        }
      }
      ctx.putImageData(img, 0, 0);
      return canvas.toDataURL('image/png');
    };

    const existing = document.getElementById('lg-svg-filters');
    if (existing) existing.remove();

    const svg = document.createElementNS(SVG_NS, 'svg');
    svg.id = 'lg-svg-filters';
    svg.setAttribute('width', '0');
    svg.setAttribute('height', '0');
    svg.setAttribute('aria-hidden', 'true');
    svg.style.cssText = 'position:fixed;width:0;height:0;overflow:hidden;pointer-events:none;';
    const defs = document.createElementNS(SVG_NS, 'defs');
    svg.appendChild(defs);

    const configs = {
      nav: { id: 'lg-refract-nav', selector: '.nav', w: 660, h: 48, r: 24, bevel: 10.5, scale: 16 },
      profile: { id: 'lg-refract-profile', selector: '.profile', w: 274, h: 430, r: 28, bevel: 11, scale: 14 },
      card: { id: 'lg-refract-card', selector: '.project', w: 320, h: 260, r: 18, bevel: 10.5, scale: 12 },
      pill: { id: 'lg-refract-pill', selector: '.rq-pill', w: 320, h: 52, r: 20, bevel: 9.5, scale: 10 },
    };

    const nodes = {};
    Object.entries(configs).forEach(([key, cfg]) => {
      const filter = document.createElementNS(SVG_NS, 'filter');
      filter.setAttribute('id', cfg.id);
      filter.setAttribute('x', '0%');
      filter.setAttribute('y', '0%');
      filter.setAttribute('width', '100%');
      filter.setAttribute('height', '100%');
      filter.setAttribute('color-interpolation-filters', 'sRGB');

      const feImage = document.createElementNS(SVG_NS, 'feImage');
      feImage.setAttribute('x', '0');
      feImage.setAttribute('y', '0');
      feImage.setAttribute('width', '100%');
      feImage.setAttribute('height', '100%');
      feImage.setAttribute('preserveAspectRatio', 'none');
      feImage.setAttribute('result', 'map');

      const feDisp = document.createElementNS(SVG_NS, 'feDisplacementMap');
      feDisp.setAttribute('in', 'SourceGraphic');
      feDisp.setAttribute('in2', 'map');
      feDisp.setAttribute('scale', String(cfg.scale));
      feDisp.setAttribute('xChannelSelector', 'R');
      feDisp.setAttribute('yChannelSelector', 'G');

      filter.appendChild(feImage);
      filter.appendChild(feDisp);
      defs.appendChild(filter);
      nodes[key] = { feImage, feDisp, cfg };
    });

    document.body.appendChild(svg);

    const updateFilter = (key) => {
      const { feImage, cfg } = nodes[key];
      const el = document.querySelector(cfg.selector);
      let w = cfg.w;
      let h = cfg.h;
      let r = cfg.r;
      if (el) {
        const rect = el.getBoundingClientRect();
        if (rect.width > 10 && rect.height > 10) {
          w = rect.width;
          h = rect.height;
          const br = parseFloat(window.getComputedStyle(el).borderTopLeftRadius);
          if (!Number.isNaN(br)) r = Math.min(br, Math.min(w, h) / 2);
        }
      }
      const uri = buildBevelMap(w, h, r, cfg.bevel);
      if (uri) {
        feImage.setAttribute('href', uri);
        feImage.setAttributeNS(XLINK_NS, 'xlink:href', uri);
      }
    };

    Object.keys(nodes).forEach(updateFilter);
    document.documentElement.classList.add('lg-refract-supported');

    if (window.ResizeObserver) {
      let timer = 0;
      const ro = new ResizeObserver(() => {
        window.clearTimeout(timer);
        timer = window.setTimeout(() => {
          ['nav', 'profile'].forEach(updateFilter);
        }, 120);
      });
      ['.nav', '.profile'].forEach(sel => {
        const el = document.querySelector(sel);
        if (el) ro.observe(el);
      });
    }

    window.__lgRefract = {
      isSupported: true,
      setEnabled(enabled) {
        document.documentElement.classList.toggle('lg-refract-supported', Boolean(enabled));
      },
      setScale(value) {
        const base = Number(value);
        if (Number.isNaN(base)) return;
        const ratios = { nav: 1.0, profile: 0.875, card: 0.75, pill: 0.625 };
        Object.entries(nodes).forEach(([key, { feDisp }]) => {
          feDisp.setAttribute('scale', String(Math.max(0, base * ratios[key]).toFixed(1)));
        });
      },
    };
  }

  function initHonorLightbox() {
    const cards = Array.from(document.querySelectorAll('a.honor-card[href]'));
    if (!cards.length || typeof HTMLDialogElement === 'undefined') return;

    const items = cards.map(card => {
      const img = card.querySelector('img');
      const titleEl = card.querySelector('.honor-title');
      const orgEl = card.querySelector('.honor-org');
      const yearEl = card.querySelector('.project-year');
      return {
        src: card.getAttribute('href'),
        alt: img ? img.getAttribute('alt') || '' : '',
        title: titleEl ? titleEl.textContent.trim() : '',
        org: [yearEl ? yearEl.textContent.trim() : '', orgEl ? orgEl.textContent.trim() : ''].filter(Boolean).join(' · '),
      };
    });

    const dialog = document.createElement('dialog');
    dialog.className = 'honor-lightbox';
    dialog.setAttribute('aria-label', 'Certificate preview');
    dialog.innerHTML =
      '<div class="honor-lb-head">' +
        '<div class="honor-lb-meta">' +
          '<span class="honor-lb-title"></span>' +
          '<span class="honor-lb-org"></span>' +
        '</div>' +
        '<button type="button" class="honor-lb-close" aria-label="Close preview">&times;</button>' +
      '</div>' +
      '<div class="honor-lb-stage">' +
        '<button type="button" class="honor-lb-nav honor-lb-prev" aria-label="Previous certificate">&#8249;</button>' +
        '<img alt="">' +
        '<button type="button" class="honor-lb-nav honor-lb-next" aria-label="Next certificate">&#8250;</button>' +
      '</div>' +
      '<div class="honor-lb-foot">' +
        '<span class="honor-lb-count"></span>' +
        '<a class="honor-lb-orig" target="_blank" rel="noopener noreferrer">Open original ↗</a>' +
      '</div>';
    document.body.appendChild(dialog);

    const lbImg = dialog.querySelector('img');
    const lbTitle = dialog.querySelector('.honor-lb-title');
    const lbOrg = dialog.querySelector('.honor-lb-org');
    const lbCount = dialog.querySelector('.honor-lb-count');
    const lbOrig = dialog.querySelector('.honor-lb-orig');
    const btnClose = dialog.querySelector('.honor-lb-close');
    const btnPrev = dialog.querySelector('.honor-lb-prev');
    const btnNext = dialog.querySelector('.honor-lb-next');

    let index = 0;
    const render = (i) => {
      index = (i + items.length) % items.length;
      const item = items[index];
      lbImg.src = item.src;
      lbImg.alt = item.alt;
      lbTitle.textContent = item.title;
      lbOrg.textContent = item.org;
      lbCount.textContent = `${index + 1} / ${items.length}`;
      lbOrig.href = item.src;
    };

    cards.forEach((card, i) => {
      card.addEventListener('click', (e) => {
        if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
        e.preventDefault();
        render(i);
        dialog.showModal();
      });
    });

    btnClose.addEventListener('click', () => dialog.close());
    btnPrev.addEventListener('click', () => render(index - 1));
    btnNext.addEventListener('click', () => render(index + 1));
    dialog.addEventListener('click', (e) => {
      if (e.target === dialog) dialog.close();
    });
    dialog.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowLeft') render(index - 1);
      else if (e.key === 'ArrowRight') render(index + 1);
    });
  }

  // Masonry auto-flow for project cards: each card spans as many 1px rows as
  // its rendered height (+ gap), so cards pack by height with grid dense flow.
  function initProjectMasonry() {
    const grids = document.querySelectorAll('.project-grid--cards');
    if (!grids.length) return;
    grids.forEach(grid => {
      const cards = () => Array.from(grid.children).filter(el => el.classList.contains('project'));
      let frame = 0;
      const layout = () => {
        frame = 0;
        const gap = parseFloat(getComputedStyle(grid).columnGap) || 13;
        const single = getComputedStyle(grid).gridTemplateColumns.split(' ').length <= 1;
        if (single) {
          grid.classList.remove('is-masonry');
          cards().forEach(c => { c.style.gridRowEnd = ''; });
          return;
        }
        grid.classList.add('is-masonry');
        cards().forEach(c => {
          const h = c.getBoundingClientRect().height;
          c.style.gridRowEnd = 'span ' + Math.max(1, Math.ceil(h + gap));
        });
      };
      const schedule = () => { if (!frame) frame = requestAnimationFrame(layout); };
      layout();
      window.addEventListener('resize', schedule);
      window.addEventListener('load', schedule);
      grid.querySelectorAll('img, video').forEach(m => {
        m.addEventListener('load', schedule);
        m.addEventListener('loadedmetadata', schedule);
      });
      grid.querySelectorAll('details').forEach(d => d.addEventListener('toggle', schedule));
      if (window.ResizeObserver) {
        const ro = new ResizeObserver(schedule);
        cards().forEach(c => ro.observe(c));
      }
    });
  }

  function initPublicationFilters() {
    const section = document.getElementById('publications');
    if (!section) return;
    const bar = section.querySelector('.pub-filters');
    const papers = Array.from(section.querySelectorAll('.paper'));
    if (!bar || !papers.length) return;

    const yearSet = new Set();
    papers.forEach(paper => {
      let year = (paper.dataset.year || '').trim();
      if (!year) {
        const venue = paper.querySelector('.venue');
        const m = venue && venue.textContent.match(/(?:19|20)\d{2}/);
        if (m) year = m[0];
      }
      if (year) {
        paper.dataset.year = year;
        yearSet.add(year);
      }
    });

    const years = Array.from(yearSet).sort((a, b) => Number(b) - Number(a));
    if (!years.length) return;

    const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    bar.innerHTML = '';

    const makeBtn = (label, value, pressed) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'pub-filter';
      btn.dataset.year = value;
      btn.setAttribute('aria-pressed', pressed ? 'true' : 'false');
      btn.textContent = label;
      return btn;
    };

    const buttons = [makeBtn('All', 'all', true)];
    years.forEach(y => buttons.push(makeBtn(y, y, false)));
    buttons.forEach(b => bar.appendChild(b));

    const applyFilter = (selected) => {
      buttons.forEach(b => b.setAttribute('aria-pressed', b.dataset.year === selected ? 'true' : 'false'));
      papers.forEach(paper => {
        const show = selected === 'all' || paper.dataset.year === selected;
        paper.hidden = !show;
        const videos = paper.querySelectorAll('video[data-ambient]');
        videos.forEach(v => {
          if (!show && !v.paused) {
            v.pause();
          } else if (show && !reduced && !document.hidden) {
            const p = v.play();
            if (p && typeof p.catch === 'function') p.catch(() => {});
          }
        });
      });
    };

    bar.addEventListener('click', (e) => {
      const btn = e.target.closest('.pub-filter');
      if (!btn || !bar.contains(btn)) return;
      applyFilter(btn.dataset.year || 'all');
    });
  }

  initNavigation();
  initLiquidGlassGlow();
  initLiquidGlassRefraction();
  initAmbientVideos();
  initPublicationFilters();
  initHonorLightbox();
  initProjectMasonry();
  initPostReader();
})();
