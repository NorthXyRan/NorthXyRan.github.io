let NEWS = [];
let PUBS = [];

let newsPage = 1;
const newsPerPage = 3;
let currentFilter = "all";

const THEME_KEY = "nx_theme";

// Add resource types here; papers only need the matching front matter field.
const PUBLICATION_RESOURCES = [
  { key: "pdf", label: "PDF", icon: "fa-solid fa-file-pdf" },
  { key: "video", label: "Video", icon: "fa-solid fa-circle-play" },
  { key: "code", label: "Code", icon: "fa-brands fa-github" },
  { key: "project", label: "Project", icon: "fa-solid fa-globe" },
  { key: "slides", label: "Slides", icon: "fa-solid fa-file-powerpoint" },
];

function escapeHtml(value) {
  const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  return String(value ?? "").replace(/[&<>"']/g, (char) => entities[char]);
}

function resourceUrl(value) {
  if (typeof value !== "string" || !value.trim()) return "";
  try {
    const url = new URL(value.trim(), window.location.href);
    return ["http:", "https:"].includes(url.protocol) ? value.trim() : "";
  } catch {
    return "";
  }
}

function categoryId(label) {
  // Keep user keywords separate from the built-in overview and from venue CSS
  // slugs: “All”, “Human AI”, and “Human-AI” are valid, distinct categories.
  return "keyword:" + encodeURIComponent(label.trim().toLowerCase().replace(/\s+/g, " "));
}

function venueClass(label) {
  return label.trim().toLowerCase().replace(/\s+/g, "-");
}

function normalizePublication(p) {
  const keywords = Array.isArray(p.keywords) ? p.keywords : String(p.keywords || "").split(",");
  return {
    title: p.title || "",
    year: Number(p.year) || 0,
    venue: p.venue || "",
    venueShort: p.venue_short || "",
    authors: Array.isArray(p.authors) ? p.authors : [],
    teaser: resourceUrl(p.teaser),
    url: resourceUrl(p.url),
    abstractHtml: p.abstract_html || "",
    venueLogo: resourceUrl(p.venue_logo),
    venueUrl: resourceUrl(p.venue_url),
    categories: keywords.map((keyword) => String(keyword).trim()).filter(Boolean)
      .map((label) => ({ id: categoryId(label), label })),
    resources: PUBLICATION_RESOURCES.map((resource) => ({
      ...resource,
      href: resourceUrl(p[resource.key]),
    })).filter(({ key, href }) => href || (key === "pdf" && p.pdf === "")),
  };
}

function renderAuthors(authors) {
  return authors.filter((author) => author && author.name).map((author) => {
    let content = escapeHtml(author.name);
    const url = resourceUrl(author.url);
    if (url) content = `<a href="${escapeHtml(url)}" target="_blank" rel="noopener">${content}</a>`;
    if (author.emphasis) content = `<strong>${content}</strong>`;
    return content;
  }).join(", ");
}

function renderPublicationLinks(resources) {
  return resources.map(({ href, label, icon }) => {
    const content = `<i class="${icon}" aria-hidden="true"></i><span>${label}</span>`;
    return href
      ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener">${content}</a>`
      : `<button type="button" class="pub-link-placeholder" disabled>${content}</button>`;
  }).join("");
}

function renderPublicationMedia(publication) {
  if (!publication.teaser) return "";

  const src = escapeHtml(publication.teaser);
  const title = escapeHtml(publication.title);
  const { pathname } = new URL(publication.teaser, window.location.href);
  if (!/\.(?:mp4|m4v|mov|webm|ogv|ogg)$/i.test(pathname)) {
    return `<img src="${src}" alt="${title}" loading="lazy" />`;
  }

  return `<video class="pub-teaser" src="${src}" aria-label="${title} teaser"
    autoplay muted loop playsinline preload="metadata"></video>`;
}

function onMediaChange(mq, handler) {
  if (!mq) return;
  if (typeof mq.addEventListener === "function") mq.addEventListener("change", handler);
  else if (typeof mq.addListener === "function") mq.addListener(handler);
}

function prefersReducedMotion() {
  return Boolean(window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
}

function emitTopbarStateChange() {
  if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof Event === "function") {
    window.dispatchEvent(new Event("topbarstatechange"));
  }
}

function getStoredTheme() {
  try {
    const t = localStorage.getItem(THEME_KEY);
    return t === "dark" || t === "light" ? t : null;
  } catch {
    return null;
  }
}

function getSystemTheme() {
  return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;

  const btn = document.querySelector(".theme-btn");
  if (!btn) return;

  const next = theme === "dark" ? "light" : "dark";
  btn.setAttribute("aria-label", `Switch to ${next} mode`);
  btn.setAttribute("aria-pressed", theme === "dark" ? "true" : "false");
  btn.classList.toggle("is-dark", theme === "dark");
}

function setupThemeToggle() {
  const btn = document.querySelector(".theme-btn");
  if (!btn) return;

  const initial = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
  applyTheme(initial);

  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    const current = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {}
  });

  // Follow system changes only when user hasn't set an explicit preference.
  onMediaChange(window.matchMedia?.("(prefers-color-scheme: dark)"), () => {
    if (getStoredTheme() === null) applyTheme(getSystemTheme());
  });
}

function setupMenuNav() {
  const chrome = document.querySelector(".topbar-chrome");
  const nav = document.querySelector(".site-nav");
  const btn = document.querySelector(".menu-btn");
  if (!nav || !btn) return;

  function setMenuOpen(open) {
    const isOpen = nav.classList.contains("is-open");
    if (open === isOpen) return;
    nav.classList.toggle("is-open", open);
    btn.classList.toggle("is-open", open);
    chrome?.classList.toggle("is-menu-open", open);
    btn.setAttribute("aria-expanded", String(open));
    btn.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    emitTopbarStateChange();
  }

  const mobileViewport = window.matchMedia?.("(max-width: 820px)");
  onMediaChange(mobileViewport, () => {
    if (!mobileViewport.matches) setMenuOpen(false);
  });

  btn.addEventListener("click", (e) => {
    e.stopPropagation();
    setMenuOpen(!nav.classList.contains("is-open"));
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && nav.classList.contains("is-open")) {
      setMenuOpen(false);
      btn.focus();
    }
  });

  document.addEventListener("click", (e) => {
    const target = e.target;
    if (!(target instanceof HTMLElement)) return;

    if (target.closest(".is-top")) {
      e.preventDefault();
      window.scrollTo({ top: 0, behavior: prefersReducedMotion() ? "auto" : "smooth" });
      setMenuOpen(false);
      return;
    }

    if (nav.classList.contains("is-open") && (target.closest(".site-nav a") || !target.closest(".topbar-chrome"))) {
      setMenuOpen(false);
    }
  });
}

function updatePager() {
  const pager = document.querySelector(".pager");
  if (!pager) return;
  const focusedButton = document.activeElement?.closest("[data-news-page]");
  const focusedPage = focusedButton && pager.contains(focusedButton) ? focusedButton.dataset.newsPage : null;

  const maxPage = Math.max(1, Math.ceil(NEWS.length / newsPerPage));
  const isMobile =
    typeof window !== "undefined" &&
    window.matchMedia &&
    window.matchMedia("(max-width: 820px)").matches;

  if (maxPage <= 1) {
    pager.style.display = "none";
    newsPage = 1;
    return;
  }

  pager.style.display = "flex";

  // Show a sliding 2-page window on mobile to keep the header row compact.
  const start = isMobile ? Math.min(newsPage, Math.max(1, maxPage - 1)) : 1;
  const end = isMobile ? Math.min(maxPage, start + 1) : maxPage;
  let pagesHtml = "";
  for (let i = start; i <= end; i += 1) {
    const active = i === newsPage;
    pagesHtml += `<button class="pager-num${active ? " is-active" : ""}" data-news-page="${i}" aria-label="News page ${i}"${active ? ' aria-current="page"' : ""}>${i}</button>`;
  }

  pager.innerHTML = `
    <button class="pager-btn" data-news-page="prev" aria-label="Previous news page" ${newsPage === 1 ? "disabled" : ""}>‹</button>
    ${pagesHtml}
    <button class="pager-btn" data-news-page="next" aria-label="Next news page" ${newsPage === maxPage ? "disabled" : ""}>›</button>
  `;

  if (focusedPage) {
    const previous = pager.querySelector(`[data-news-page="${focusedPage}"]`);
    const current = pager.querySelector(`[data-news-page="${newsPage}"]`);
    (previous && !previous.disabled ? previous : current)?.focus();
  }
}

function setupNewsPager() {
  onMediaChange(window.matchMedia?.("(max-width: 820px)"), updatePager);
}

function renderNews() {
  const start = (newsPage - 1) * newsPerPage;
  const list = NEWS.slice(start, start + newsPerPage);
  const box = document.getElementById("news-list");
  box.innerHTML = list
    .map(
      (n) => `
      <article class="news-row">
        <div class="news-date">${escapeHtml(n.date)}</div>
        <div class="news-text">${n.text ?? ""}</div>
      </article>
    `
    )
    .join("") || '<p class="content-status">No news yet.</p>';

  updatePager();
}

async function loadJsonList(path) {
  const res = await fetch(path, { cache: "no-cache" });
  if (!res.ok) throw new Error(`Failed to load ${path}: ${res.status}`);
  const parsed = await res.json();
  if (!Array.isArray(parsed) || parsed.some((entry) => !entry || typeof entry !== "object" || Array.isArray(entry))) {
    throw new Error(`Expected a list of records in ${path}`);
  }
  return parsed;
}

function showLoadError(id, label, error) {
  console.error(error);
  document.getElementById(id).innerHTML = `<p class="content-status" role="alert">Unable to load ${label}. Please refresh to try again.</p>`;
}

async function loadNewsFromJson() {
  try {
    NEWS = await loadJsonList("/data/news.json");
    newsPage = 1;
    renderNews();
  } catch (error) {
    showLoadError("news-list", "news", error);
  }
}

async function loadPubsFromJson() {
  try {
    PUBS = (await loadJsonList("/data/publications.json"))
      .map(normalizePublication)
      .sort((a, b) => b.year - a.year);
    renderPublicationFilters();
    renderPubs();
  } catch (error) {
    showLoadError("pub-list", "publications", error);
  }
}

function renderPublicationFilters() {
  const categories = new Map();
  PUBS.forEach((p) => p.categories.forEach(({ id, label }) => {
    if (!categories.has(id)) categories.set(id, label);
  }));
  if (currentFilter !== "all" && !categories.has(currentFilter)) currentFilter = "all";
  const filters = [["all", "All (by Year)"], ...Array.from(categories).sort((a, b) => a[1].localeCompare(b[1]))];
  document.querySelector(".pub-tabs").innerHTML = filters.map(([id, label]) => `
    <button type="button" class="tab${id === currentFilter ? " is-active" : ""}"
      data-filter="${escapeHtml(id)}" aria-pressed="${id === currentFilter}" aria-controls="pub-list">${escapeHtml(label)}</button>
  `).join("");
}

function renderPubs() {
  const data = PUBS.filter((p) => currentFilter === "all" || p.categories.some((category) => category.id === currentFilter));
  const box = document.getElementById("pub-list");
  box.innerHTML = data
    .map(
      (p, idx) => `
      <article class="pub-card${p.teaser ? "" : " pub-card--no-teaser"}">
        ${renderPublicationMedia(p)}
        <div class="pub-body">
          <h3 class="pub-title">
            ${
              p.url
                ? `<a href="${escapeHtml(p.url)}" target="_blank" rel="noopener">${escapeHtml(p.title)}</a>`
                : escapeHtml(p.title)
            }
          </h3>
          <div class="pub-header${p.venueLogo ? "" : " pub-header--no-logo"}">
            <div class="pub-header-main">
              <div class="pub-meta">
                ${
                  p.venue
                    ? `<span class="venue-tag ${
                        p.venueShort ? `tag-${escapeHtml(venueClass(String(p.venueShort)))}` : "tag-default"
                      }">${escapeHtml(p.venue)}</span>`
                    : ""
                }
              </div>
              <p class="pub-authors">${renderAuthors(p.authors)}</p>
            </div>
            ${
              p.venueLogo
                ? `<div class="pub-header-logo">
                     <div class="pub-logo-surface">
                     ${
                       p.venueUrl
                         ? `<a href="${escapeHtml(p.venueUrl)}" target="_blank" rel="noopener">`
                         : ""
                     }
                       <img src="${escapeHtml(p.venueLogo)}" alt="${escapeHtml(p.venue)} logo" />
                     ${p.venueUrl ? "</a>" : ""}
                     </div>
                   </div>`
                : ""
            }
          </div>
          <div class="pub-links-row">
            <div class="pub-links">
              ${renderPublicationLinks(p.resources)}
            </div>
            ${
              p.abstractHtml
                ? `<button type="button" class="pub-abstract-toggle" aria-expanded="false" aria-controls="pub-abstract-${idx}">
                     Abstract <span class="pub-abstract-arrow" aria-hidden="true">▼</span>
                   </button>`
                : ""
            }
          </div>
          ${
            p.abstractHtml
              ? `<div class="pub-abstract" id="pub-abstract-${idx}" hidden>${p.abstractHtml}</div>`
              : ""
          }
        </div>
      </article>
    `
    )
    .join("") || '<p class="content-status">No publications yet.</p>';
  syncReducedMotionVideos();
}

document.addEventListener("click", (e) => {
  const target = e.target;
  if (!(target instanceof HTMLElement)) return;

  const pageNumBtn = target.closest(".pager-num");
  if (pageNumBtn && !pageNumBtn.disabled) {
    newsPage = Number(pageNumBtn.dataset.newsPage) || 1;
    renderNews();
    return;
  }

  const prevBtn = target.closest('[data-news-page="prev"]');
  if (prevBtn && !prevBtn.disabled) {
    newsPage = Math.max(1, newsPage - 1);
    renderNews();
    return;
  }

  const nextBtn = target.closest('[data-news-page="next"]');
  if (nextBtn && !nextBtn.disabled) {
    const maxPage = Math.max(1, Math.ceil(NEWS.length / newsPerPage));
    newsPage = Math.min(maxPage, newsPage + 1);
    renderNews();
    return;
  }

  const abstractBtn = target.closest(".pub-abstract-toggle");
  if (abstractBtn) {
    const box = document.getElementById(abstractBtn.getAttribute("aria-controls"));
    if (box) {
      const isOpen = box.hidden;
      box.hidden = !isOpen;
      abstractBtn.setAttribute("aria-expanded", String(isOpen));
      abstractBtn.classList.toggle("is-open", isOpen);
    }
    return;
  }

  const tabBtn = target.closest(".tab");
  if (tabBtn) {
    currentFilter = tabBtn.dataset.filter || "all";
    document.querySelectorAll(".tab").forEach((tab) => {
      const isActive = tab === tabBtn;
      tab.classList.toggle("is-active", isActive);
      tab.setAttribute("aria-pressed", String(isActive));
    });
    renderPubs();
  }
});

function setupScrollChrome() {
  if (typeof window === "undefined" || typeof window.addEventListener !== "function") return () => {};
  const root = document.documentElement;
  const title = document.querySelector(".name");
  const navItems = Array.from(document.querySelectorAll?.(".nav-item[data-section]") || []);
  const sectionIds = Array.from(new Set(navItems.map((item) => item.dataset.section).filter(Boolean)));
  const sectionEls = sectionIds
    .map((id) => [id, document.getElementById(id)])
    .filter(([, el]) => Boolean(el));
  const mobileMq = window.matchMedia?.("(max-width: 820px)");

  let lastActiveId = "";
  let lastPastTitle = null;
  let scrollRaf = 0;

  function setActiveSection(activeId) {
    if (activeId === lastActiveId) return;
    lastActiveId = activeId;
    navItems.forEach((item) => {
      const isMatch = item.dataset.section === activeId;
      item.classList.toggle("is-active", isMatch);
      if (isMatch) item.setAttribute("aria-current", "true");
      else item.removeAttribute("aria-current");
    });
  }

  function syncScrollState() {
    scrollRaf = 0;
    const y = window.scrollY || window.pageYOffset || 0;
    const barBottom = mobileMq?.matches ? 60 : 64;
    const triggerLine = barBottom + Math.min(140, (window.innerHeight || 800) * 0.22);
    const titleBottom = title ? title.getBoundingClientRect().bottom : 0;
    const isPastTitle = titleBottom <= 16;

    if (isPastTitle !== lastPastTitle) {
      lastPastTitle = isPastTitle;
      root.classList.toggle("is-past-title", isPastTitle);
      emitTopbarStateChange();
    }

    const atBottom =
      window.innerHeight + y >= (document.documentElement.scrollHeight || 0) - 8;
    let current = sectionEls[0]?.[0] || "bio";
    if (atBottom && sectionEls.length) {
      current = sectionEls[sectionEls.length - 1][0];
    } else if (y > 32) {
      for (let i = 0; i < sectionEls.length; i += 1) {
        const [id, el] = sectionEls[i];
        if (el.getBoundingClientRect().top <= triggerLine) {
          current = id;
        }
      }
    }
    setActiveSection(current);
  }

  function scheduleSync() {
    if (scrollRaf) return;
    if (typeof window.requestAnimationFrame === "function") {
      scrollRaf = window.requestAnimationFrame(syncScrollState);
    } else {
      syncScrollState();
    }
  }

  navItems.forEach((item) => {
    item.addEventListener("click", () => {
      if (item.dataset.section) setActiveSection(item.dataset.section);
    });
  });

  syncScrollState();
  window.addEventListener("scroll", scheduleSync, { passive: true });
  window.addEventListener("resize", scheduleSync, { passive: true });
  return scheduleSync;
}

function syncReducedMotionVideos() {
  if (!prefersReducedMotion()) return;
  document.querySelectorAll?.("video.pub-teaser").forEach((video) => {
    video.autoplay = false;
    video.pause?.();
  });
}

function setupTopbarSnow() {
  if (typeof window === "undefined" || typeof document.createElement !== "function") return;
  const chrome = document.querySelector(".topbar-chrome");
  const backdrop = document.querySelector(".topbar-backdrop") || chrome;
  const canvas = document.querySelector(".topbar-snow");
  if (!chrome || !backdrop || !canvas || typeof canvas.getContext !== "function") return;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  // Pre-render a soft-edged circular snow sprite once for crisp, zero-cost drawing.
  const sprite = document.createElement("canvas");
  sprite.width = 32;
  sprite.height = 32;
  const sctx = sprite.getContext("2d");
  if (sctx) {
    const grad = sctx.createRadialGradient(16, 16, 2, 16, 16, 15);
    grad.addColorStop(0, "rgba(255, 255, 255, 1)");
    grad.addColorStop(0.55, "rgba(255, 255, 255, 0.88)");
    grad.addColorStop(1, "rgba(255, 255, 255, 0)");
    sctx.fillStyle = grad;
    sctx.fillRect(0, 0, 32, 32);
  }

  document.documentElement.classList.add("has-snow-canvas");

  const mobileMq = window.matchMedia?.("(max-width: 820px)");
  const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)");

  let width = 0;
  let height = 0;
  let dpr = 1;
  let flakes = [];
  let rafId = 0;
  let lastTime = 0;

  function makeFlake(randomY = true) {
    const depth = Math.random(); // 0 = far, 1 = near
    return {
      x: Math.random() * Math.max(width, 320),
      y: randomY ? Math.random() * Math.max(height, 320) : -8 - Math.random() * 24,
      r: 1.2 + depth * 2.6,
      alpha: 0.28 + depth * 0.62,
      vy: 14 + depth * 28,
      vx: 4 + (depth - 0.3) * 10,
      swayAmp: 6 + depth * 12,
      swayFreq: 0.9 + Math.random() * 1.4,
      phase: Math.random() * Math.PI * 2,
    };
  }

  function renderFrame(timeSec, dt) {
    if (!width || !height) return;
    const fieldH = Math.max(height, 260);
    ctx.clearRect(0, 0, width, height);
    for (let i = 0; i < flakes.length; i += 1) {
      const f = flakes[i];
      if (dt > 0) {
        f.y += f.vy * dt;
        f.x += (f.vx + Math.sin(timeSec * f.swayFreq + f.phase) * f.swayAmp) * dt;
        if (f.y - f.r > fieldH) {
          f.y = -f.r - Math.random() * 12;
          f.x = Math.random() * width;
        }
        if (f.x - f.r > width) f.x = -f.r;
        else if (f.x + f.r < 0) f.x = width + f.r;
      }
      if (f.y + f.r < 0 || f.y - f.r > height) continue;
      ctx.globalAlpha = f.alpha;
      const size = f.r * 2.3;
      ctx.drawImage(sprite, f.x - size / 2, f.y - size / 2, size, size);
    }
    ctx.globalAlpha = 1;
  }

  function syncCanvasSize() {
    // Use untransformed layout dimensions so CSS transform animations never trigger canvas reallocation.
    const nextW = Math.max(1, Math.round(backdrop.offsetWidth || backdrop.getBoundingClientRect().width));
    const nextH = Math.max(1, Math.round(backdrop.offsetHeight || backdrop.getBoundingClientRect().height));
    const nextDpr = Math.min(window.devicePixelRatio || 1, 2);
    if (nextW === width && nextH === height && nextDpr === dpr) return;

    const prevW = width;
    const prevH = height;
    width = nextW;
    height = nextH;
    dpr = nextDpr;
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    if (prevW > 0 && prevH > 0 && (prevW !== width || prevH !== height)) {
      const prevFieldH = Math.max(prevH, 260);
      const nextFieldH = Math.max(height, 260);
      for (let i = 0; i < flakes.length; i += 1) {
        flakes[i].x = (flakes[i].x / prevW) * width;
        flakes[i].y = (flakes[i].y / prevFieldH) * nextFieldH;
      }
    }

    const fieldH = Math.max(height, 260);
    const targetCount = Math.max(32, Math.min(130, Math.round((width * fieldH) / 3600)));
    while (flakes.length < targetCount) flakes.push(makeFlake(true));
    if (flakes.length > targetCount) flakes.length = targetCount;

    // Paint immediately after bitmap allocation so the canvas is never blank for even a single frame.
    const nowSec = (window.performance?.now?.() || 0) / 1000;
    renderFrame(nowSec, 0);
  }

  function isBackdropVisible() {
    return (
      document.documentElement.classList.contains("is-past-title") ||
      chrome.classList.contains("is-menu-open")
    );
  }

  function tick(now) {
    const dt = lastTime ? Math.min(0.05, (now - lastTime) / 1000) : 0.016;
    lastTime = now;
    renderFrame(now / 1000, dt);
    rafId = window.requestAnimationFrame(tick);
  }

  function updateLoopState() {
    syncCanvasSize();
    const shouldAnimate = !document.hidden && !reducedMotion?.matches && isBackdropVisible();
    if (!shouldAnimate) {
      if (rafId) {
        window.cancelAnimationFrame(rafId);
        rafId = 0;
      }
      lastTime = 0;
      return;
    }
    if (!rafId) {
      lastTime = 0;
      rafId = window.requestAnimationFrame(tick);
    }
  }

  if (typeof ResizeObserver === "function") {
    new ResizeObserver(() => {
      syncCanvasSize();
    }).observe(backdrop);
  } else {
    window.addEventListener("resize", syncCanvasSize, { passive: true });
  }

  window.addEventListener("topbarstatechange", updateLoopState);
  document.addEventListener("visibilitychange", updateLoopState);
  onMediaChange(reducedMotion, updateLoopState);
  onMediaChange(mobileMq, updateLoopState);

  updateLoopState();
}

document.addEventListener("DOMContentLoaded", async () => {
  setupThemeToggle();
  setupMenuNav();
  const resyncScrollChrome = setupScrollChrome();
  setupTopbarSnow();
  setupNewsPager();
  await Promise.all([loadNewsFromJson(), loadPubsFromJson()]);
  resyncScrollChrome();
});
