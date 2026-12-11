// Dependency-free browser behavior regressions: node --test scripts/test_site.js
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../assets/js/site.js"), "utf8");

function page() {
  const listeners = new Map();
  const viewport = { matches: false, addEventListener: (_, callback) => { viewport.change = callback; } };
  let document;

  // Only the buttons replaced by the real renderer need a DOM in these tests.
  class Element {
    constructor(attributes = {}, parent = null) {
      this.attributes = attributes;
      this.parentElement = parent;
      this.dataset = {};
      this.children = [];
      this.style = {};
      this.disabled = "disabled" in attributes;
      this.hidden = false;
      Object.entries(attributes).forEach(([key, value]) => {
        if (key.startsWith("data-")) this.dataset[key.slice(5).replace(/-([a-z])/g, (_, letter) => letter.toUpperCase())] = value;
      });
      const classes = new Set((attributes.class || "").split(/\s+/));
      this.classList = {
        contains: (name) => classes.has(name),
        add: (name) => classes.add(name),
        toggle(name, force) {
          if (force ?? !classes.has(name)) classes.add(name);
          else classes.delete(name);
        },
      };
    }
    set innerHTML(html) {
      if (document && this.contains(document.activeElement)) document.activeElement = document.body;
      this.html = html;
      this.children = Array.from(html.matchAll(/<button\b([^>]*)>([\s\S]*?)<\/button>/g), ([, attributes, body]) => {
        const values = {};
        for (const [, name, value] of attributes.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) values[name] = value ?? "";
        const button = new Element(values, this);
        button.textContent = body.replace(/<[^>]+>/g, "").trim();
        return button;
      });
    }
    get innerHTML() { return this.html || ""; }
    matches(selector) {
      if (selector.startsWith(".")) return this.classList.contains(selector.slice(1));
      const [, attribute, value] = selector.match(/^\[([\w-]+)(?:="([^"]*)")?\]$/) || [];
      return attribute !== undefined && attribute in this.attributes && (value === undefined || this.attributes[attribute] === value);
    }
    closest(selector) { return this.matches(selector) ? this : this.parentElement?.closest(selector) || null; }
    contains(element) { return Boolean(element && (element === this || this.children.some((child) => child.contains(element)))); }
    querySelector(selector) { return this.children.find((child) => child.matches(selector)) || null; }
    getAttribute(name) { return this.attributes[name]; }
    setAttribute(name, value) { this.attributes[name] = String(value); }
    focus() { if (!this.disabled) document.activeElement = this; }
  }

  const pager = new Element();
  const tabs = new Element();
  const newsList = new Element({ class: "news-list", "data-per-page": "3" });
  let rows = [];
  let cards = [];
  document = {
    body: new Element(),
    querySelector: (selector) => ({ ".pager": pager, ".pub-tabs": tabs })[selector] || null,
    querySelectorAll: (selector) => ({
      "#news-list .news-row": rows,
      "#pub-list .pub-card": cards,
      ".tab": tabs.children,
    })[selector] || [],
    getElementById: (id) => ({ "news-list": newsList })[id] || null,
    addEventListener: (event, callback) => listeners.set(event, callback),
  };
  document.activeElement = document.body;
  const context = vm.createContext({
    document,
    window: { location: { href: "https://example.org/" }, matchMedia: () => viewport },
    HTMLElement: Element,
    URL,
    console: { error() {} },
  });
  vm.runInContext(source, context);
  return {
    context, document, pager, tabs, newsList, viewport,
    // Mirrors the markup scripts/build.py renders into index.html.
    news(count) {
      rows = Array.from({ length: count }, (_, index) => {
        const row = new Element({ class: "news-row" });
        row.text = `News ${index + 1}`;
        return row;
      });
      vm.runInContext("newsPage = 1; renderNews(); setupNewsPager();", context);
    },
    publications(categoriesByTitle, tabHtml) {
      cards = Object.entries(categoriesByTitle).map(([title, categories]) => {
        const card = new Element({ class: "pub-card", "data-categories": categories });
        card.title = title;
        return card;
      });
      tabs.innerHTML = tabHtml;
    },
    visibleNews: () => rows.filter((row) => !row.hidden).map((row) => row.text),
    visiblePublications: () => cards.filter((card) => !card.hidden).map((card) => card.title),
    click(target) { listeners.get("click")({ target }); },
  };
}

test("publication filters hide cards outside the chosen category and keep tab state", () => {
  const view = page();
  view.publications(
    {
      "All category paper": "keyword:all",
      "Space category paper": "keyword:human%20ai",
      "Hyphen category paper": "keyword:human-ai",
      "Two category paper": "keyword:human%20ai keyword:education",
      "Uncategorized paper": "",
    },
    ['all', 'keyword:all', 'keyword:human%20ai', 'keyword:human-ai'].map((id) =>
      `<button type="button" class="tab" data-filter="${id}" aria-pressed="false">${id}</button>`).join(""),
  );
  const tab = (id) => view.tabs.children.find((button) => button.dataset.filter === id);
  for (const [id, expected] of [
    ["keyword:all", ["All category paper"]],
    ["keyword:human%20ai", ["Space category paper", "Two category paper"]],
    ["keyword:human-ai", ["Hyphen category paper"]],
    ["all", ["All category paper", "Space category paper", "Hyphen category paper", "Two category paper", "Uncategorized paper"]],
  ]) {
    view.click(tab(id));
    assert.deepEqual(view.visiblePublications(), expected, `filter ${id}`);
    assert.equal(tab(id).getAttribute("aria-pressed"), "true");
    assert.ok(tab(id).classList.contains("is-active"));
    view.tabs.children.filter((button) => button !== tab(id)).forEach((button) => {
      assert.equal(button.getAttribute("aria-pressed"), "false");
    });
  }
});

test("news pagination shows three rows per page and marks the list as paged", () => {
  const view = page();
  view.news(7);
  assert.equal(view.pager.hidden, false);
  assert.deepEqual(view.visibleNews(), ["News 1", "News 2", "News 3"]);
  assert.ok(view.newsList.classList.contains("is-paged"));
  view.click(view.pager.querySelector('[data-news-page="3"]'));
  assert.deepEqual(view.visibleNews(), ["News 7"]);
  view.click(view.pager.querySelector('[data-news-page="prev"]'));
  assert.deepEqual(view.visibleNews(), ["News 4", "News 5", "News 6"]);
});

test("a single page of news hides the pager", () => {
  const view = page();
  view.news(3);
  assert.equal(view.pager.hidden, true);
  assert.deepEqual(view.visibleNews(), ["News 1", "News 2", "News 3"]);
});

test("page size comes from the list's data-per-page attribute", () => {
  const view = page();
  view.newsList.dataset.perPage = "2";
  view.news(5);
  assert.deepEqual(view.visibleNews(), ["News 1", "News 2"]);
  assert.equal(view.pager.children.filter((button) => button.classList.contains("pager-num")).length, 3);
});

test("news pagination retains keyboard focus and updates when the viewport changes", () => {
  const view = page();
  view.news(10);
  const pageButtons = () => view.pager.children.filter((button) => button.classList.contains("pager-num"));
  assert.equal(pageButtons().length, 4);
  view.viewport.matches = true;
  view.viewport.change();
  assert.equal(pageButtons().length, 2);
  for (let index = 0; index < 3; index++) {
    const next = view.pager.querySelector('[data-news-page="next"]');
    next.focus();
    view.click(next);
    assert.ok(view.pager.contains(view.document.activeElement), "focus stays in the pager after DOM replacement");
    assert.ok(!view.document.activeElement.disabled);
  }
  assert.deepEqual(view.visibleNews(), ["News 10"]);
  assert.equal(view.document.activeElement.dataset.newsPage, "4", "the final page receives focus when Next becomes disabled");
  view.viewport.matches = false;
  view.viewport.change();
  assert.equal(pageButtons().length, 4);
});
