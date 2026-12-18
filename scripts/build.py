#!/usr/bin/env python3
"""Build the static site's index.html from Markdown content.

Run ``python3 scripts/build.py`` after editing content, or import ``build_site``
from the development server. No build timestamps are emitted, so identical
content leaves the generated file untouched.
"""

from __future__ import annotations

import argparse
from datetime import date
import os
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any
from urllib.parse import quote, urlsplit

from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
import yaml


class BuildError(ValueError):
    """An input file could not be read or contains invalid site content."""


ROOT = Path(__file__).resolve().parents[1]
SECTIONS = ("bio", "service", "miscellaneous")
# Lists rendered into the page at build time, so crawlers and link previews see
# them without running JavaScript. site.js only paginates and filters them.
LIST_PLACEHOLDERS = ("news", "news_per_page", "publication_filters", "publications", "footer")
NEWS_PER_PAGE = 3  # site.js reads this from the news list's data-per-page attribute
# Add resource types here; papers only need the matching front matter field.
PUBLICATION_RESOURCES = (
    ("pdf", "PDF", "fa-solid fa-file-pdf"),
    ("video", "Video", "fa-solid fa-circle-play"),
    ("code", "Code", "fa-brands fa-github"),
    ("project", "Project", "fa-solid fa-globe"),
    ("slides", "Slides", "fa-solid fa-file-powerpoint"),
)
VIDEO_EXTENSIONS = re.compile(r"\.(?:mp4|m4v|mov|webm|ogv|ogg)$", re.IGNORECASE)
TEXT_FIELDS = (
    "venue", "venue_short", "venue_logo", "venue_logo_dark", "venue_url",
    "url", "teaser", "pdf", "video", "code", "project", "slides",
)
URL_FIELDS = {
    "venue_logo", "venue_logo_dark", "venue_url",
    "url", "teaser", "pdf", "video", "code", "project", "slides",
}
PUBLICATION_FIELDS = {"title", "date", "authors", "keywords", *TEXT_FIELDS}


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise BuildError(f"{path}: could not read file: {exc}") from exc


SCHOOL_LINK_CLASSES = {
    "hkust": "school-link school-link-hkust",
    "scut": "school-link school-link-scut",
}
BIO_DOMAIN_BADGES = {
    "Education (AI4Ed)": "ai4ed",
    "Scientific Discovery (AI4Sci)": "ai4sci",
}


def _markdown(*, bio: bool = False, service: bool = False) -> MarkdownIt:
    md = MarkdownIt("commonmark", {"html": False})
    school_links: list[str | None] = []

    def link_open(tokens, index, options, env):
        token = tokens[index]
        title = token.attrGet("title")
        is_school = title in SCHOOL_LINK_CLASSES
        if title == "advisor":
            token.attrSet("class", "blue-link")
            token.attrs.pop("title", None)
        elif is_school:
            token.attrSet("class", SCHOOL_LINK_CLASSES[title])
            token.attrs.pop("title", None)
        href = token.attrGet("href") or ""
        if href.lower().startswith(("http://", "https://", "//")):
            token.attrSet("target", "_blank")
            token.attrSet("rel", "noopener")
        school_links.append("lead_open" if is_school else None)
        rendered = md.renderer.renderToken(tokens, index, options, env)
        if is_school:
            return (
                rendered
                + '<span class="school-link-lead">'
                + '<span class="school-link-icon" aria-hidden="true"></span>'
                + '<span class="school-link-text">'
            )
        return rendered

    def text(tokens, index, options, env):
        content = tokens[index].content
        if school_links and school_links[-1] == "lead_open":
            first, sep, rest = content.partition(" ")
            if sep:
                school_links[-1] = "body_open"
                return (
                    escapeHtml(first)
                    + '</span></span><span class="school-link-text">'
                    + sep
                    + escapeHtml(rest)
                )
        return escapeHtml(content)

    def link_close(tokens, index, options, env):
        rendered = md.renderer.renderToken(tokens, index, options, env)
        state = school_links.pop() if school_links else None
        if state == "lead_open":
            return "</span></span>" + rendered
        if state == "body_open":
            return "</span>" + rendered
        return rendered

    md.renderer.rules["link_open"] = link_open
    md.renderer.rules["text"] = text
    md.renderer.rules["link_close"] = link_close

    if bio:
        badge_close_index: int | None = None

        def strong_open(tokens, index, options, env):
            nonlocal badge_close_index
            if (
                index + 2 < len(tokens)
                and tokens[index + 1].type == "text"
                and tokens[index + 2].type == "strong_close"
                and tokens[index + 1].content in BIO_DOMAIN_BADGES
            ):
                badge_close_index = index + 2
                slug = BIO_DOMAIN_BADGES[tokens[index + 1].content]
                return f'<strong class="domain-badge domain-badge-{slug}">'
            return md.renderer.renderToken(tokens, index, options, env)

        bio_text_base = md.renderer.rules["text"]

        def bio_text(tokens, index, options, env):
            if badge_close_index is not None and index == badge_close_index - 1:
                label, sep, code = tokens[index].content.rpartition(" (")
                code_html = f' <span class="domain-badge-code">({escapeHtml(code)}</span>' if sep else ""
                # Keep the icon glued to the first word so a wrapped badge never strands it.
                first, space, rest = (label or tokens[index].content).partition(" ")
                return (
                    '<span class="domain-badge-lead">'
                    '<span class="domain-badge-icon" aria-hidden="true"></span>'
                    f"{escapeHtml(first)}</span>{space}{escapeHtml(rest)}{code_html}"
                )
            return bio_text_base(tokens, index, options, env)

        def strong_close(tokens, index, options, env):
            nonlocal badge_close_index
            if index == badge_close_index:
                badge_close_index = None
                return "</strong>"
            return md.renderer.renderToken(tokens, index, options, env)

        md.renderer.rules["strong_open"] = strong_open
        md.renderer.rules["text"] = bio_text
        md.renderer.rules["strong_close"] = strong_close

    if service:
        def heading_open(tokens, index, options, env):
            token = tokens[index]
            if token.tag == "h2":
                token.tag = "h3"
                token.attrSet("class", "service-heading")
                return (
                    md.renderer.renderToken(tokens, index, options, env)
                    + '<span class="section-marker" aria-hidden="true">##</span> '
                )
            return md.renderer.renderToken(tokens, index, options, env)

        def heading_close(tokens, index, options, env):
            if tokens[index].tag == "h2":
                tokens[index].tag = "h3"
            return md.renderer.renderToken(tokens, index, options, env)

        def paragraph_open(tokens, index, options, env):
            tokens[index].attrSet("class", "service-venue")
            return md.renderer.renderToken(tokens, index, options, env)

        md.renderer.rules.update({
            "heading_open": heading_open,
            "heading_close": heading_close,
            "paragraph_open": paragraph_open,
        })

    return md


# One emoji: a pictograph with optional variation selector, skin tone, or ZWJ joins.
_EMOJI = (
    "[\u2600-\u27bf\U0001f000-\U0001faff]"
    "[\ufe0f\U0001f3fb-\U0001f3ff]*"
    "(?:\u200d[\u2600-\u27bf\U0001f000-\U0001faff][\ufe0f\U0001f3fb-\U0001f3ff]*)*"
)
_SPACE_BEFORE_EMOJI = re.compile(" (?=" + _EMOJI + ")")


def _keep_emoji_with_text(html: str) -> str:
    """Join an emoji to the word before it, so it never wraps onto a line by itself."""
    return _SPACE_BEFORE_EMOJI.sub("\u00a0", html)


def _news(path: Path) -> list[dict[str, Any]]:
    source = _read(path)
    md = _markdown()
    # Reference-style link definitions belong to the whole Markdown file,
    # even though each news entry is rendered separately below.
    environment: dict[str, Any] = {}
    tokens = md.parse(source, environment)
    headings = [
        (token.map, tokens[index + 1].content)
        for index, token in enumerate(tokens)
        if token.type == "heading_open" and token.tag == "h2" and token.level == 0
    ]
    if not headings:
        if source.strip():
            raise BuildError(f"{path}: news entries must start with ## YYYY-MM-DD or ## Pinned")
        return []

    # Markdown counts LF lines. str.splitlines() also splits Unicode paragraph
    # separators, which would put these slices out of sync with token maps.
    lines = source.split("\n")
    if md.render("\n".join(lines[:headings[0][0][0]]), environment).strip():
        raise BuildError(f"{path}: put news content below a ## YYYY-MM-DD or ## Pinned heading")

    entries = []
    for index, (line_map, label) in enumerate(headings):
        label = label.strip()
        # "## Pinned" in any letter case, with or without the pin emoji; the page
        # draws its own icon and shows the word as written.
        pinned = label.removesuffix("📌").strip()
        if pinned.casefold() == "pinned":
            display_date, iso_date = pinned, None
        else:
            try:
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", label):
                    raise ValueError("expected YYYY-MM-DD")
                parsed = date.fromisoformat(label)
            except ValueError as exc:
                raise BuildError(
                    f"{path}:{line_map[0] + 1}: invalid news date {label!r}; "
                    "use YYYY-MM-DD or Pinned"
                ) from exc
            display_date = f"{MONTHS[parsed.month - 1]} {parsed.day}, {parsed.year}"
            iso_date = parsed.isoformat()
        end = headings[index + 1][0][0] if index + 1 < len(headings) else len(lines)
        body = "\n".join(lines[line_map[1]:end]).strip()
        text = _keep_emoji_with_text(md.render(body, environment).strip())
        if not text:
            raise BuildError(f"{path}:{line_map[0] + 1}: news entry {label!r} has no content")
        entries.append({"date": display_date, "iso": iso_date, "text": text})
    return entries


class _MetadataLoader(yaml.SafeLoader):
    """Safe YAML with duplicate fields rejected instead of silently discarded."""


def _unique_mapping(loader, node, deep=False):
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str):
            raise ValueError("metadata field names must be strings")
        if key in mapping:
            raise ValueError(f"duplicate metadata field {key!r}")
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_MetadataLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping,
)


def _front_matter(path: Path) -> tuple[dict[str, Any], str]:
    lines = _read(path).splitlines(keepends=True)
    if not lines or lines[0].rstrip() != "---":
        raise BuildError(f"{path}: start each publication with YAML metadata between --- lines")
    end = next((index for index in range(1, len(lines)) if lines[index].rstrip() == "---"), None)
    if end is None:
        raise BuildError(f"{path}: missing closing --- for publication metadata")
    try:
        metadata = yaml.load("".join(lines[1:end]), Loader=_MetadataLoader)
    except (yaml.YAMLError, ValueError) as exc:
        raise BuildError(f"{path}: invalid publication metadata: {exc}") from exc
    if not isinstance(metadata, dict):
        raise BuildError(f"{path}: publication metadata must be a mapping of field names to values")
    return metadata, "".join(lines[end + 1:]).strip()


def _string(value: Any, path: Path, field: str, *, required: bool = False) -> str:
    if not isinstance(value, str) or (required and not value.strip()):
        kind = "nonempty string" if required else "string (omit unused fields or use \"\")"
        raise BuildError(f"{path}: {field} must be a {kind}")
    return value.strip()


def _url(value: str, path: Path, field: str) -> str:
    # These fields become href/src attributes. Support normal web URLs and
    # relative site assets; reject executable schemes and malformed addresses.
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise BuildError(f"{path}: {field} is not a valid URL or relative path") from exc
    if (
        parsed.scheme.lower() not in ("", "http", "https")
        or any(ord(character) < 32 for character in value)
        or "\\" in value
        or (parsed.scheme and not parsed.netloc)
    ):
        raise BuildError(f"{path}: {field} must be an http(s) URL or relative path")
    return value


def _normalize_author_key(name: str) -> str:
    return " ".join(name.split())


def _canonical_author_key(name: str) -> str:
    normalized = _normalize_author_key(name)
    stripped = re.sub(r"[\s*†‡]+$", "", normalized)
    return stripped or normalized


def _authors_directory(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    source = _read(path)
    if not source.strip():
        return {}
    try:
        raw = yaml.load(source, Loader=_MetadataLoader)
    except (yaml.YAMLError, ValueError) as exc:
        raise BuildError(f"{path}: invalid authors directory: {exc}") from exc
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise BuildError(f"{path}: authors directory must map author names to URLs or records")

    directory: dict[str, dict[str, Any]] = {}
    for raw_name, entry in raw.items():
        name = _normalize_author_key(_string(raw_name, path, "author name", required=True))
        if re.search(r"[*†‡]$", name):
            raise BuildError(
                f"{path}: author {raw_name!r} should not end with role markers (*, †, ‡); "
                "put paper-specific markers in the publication's authors list instead"
            )
        if name in directory:
            raise BuildError(f"{path}: duplicate author entry {name!r}")

        record: dict[str, Any] = {}
        if isinstance(entry, str):
            url = _url(_string(entry, path, f"{name}.url"), path, f"{name}.url")
            if url:
                record["url"] = url
        elif isinstance(entry, dict):
            unknown = set(entry) - {"url", "emphasis"}
            if unknown:
                raise BuildError(f"{path}: unknown {name} field(s): {', '.join(sorted(unknown))}")
            if "url" in entry:
                url = _url(_string(entry["url"], path, f"{name}.url"), path, f"{name}.url")
                if url:
                    record["url"] = url
            if "emphasis" in entry:
                if type(entry["emphasis"]) is not bool:
                    raise BuildError(f"{path}: {name}.emphasis must be true or false")
                record["emphasis"] = entry["emphasis"]
        else:
            raise BuildError(f"{path}: {name} must be a URL string or a record with url/emphasis")
        directory[name] = record
    return directory


def _resolve_author(
    author: Any,
    path: Path,
    field: str,
    authors_directory: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if isinstance(author, str):
        name = _string(author, path, field, required=True)
        overrides: dict[str, Any] = {}
    elif isinstance(author, dict):
        unknown = set(author) - {"name", "url", "emphasis"}
        if unknown:
            raise BuildError(f"{path}: unknown {field} field(s): {', '.join(sorted(unknown))}")
        name = _string(author.get("name"), path, f"{field}.name", required=True)
        overrides = author
    else:
        raise BuildError(f"{path}: {field} must be an author name string or a record containing name")

    defaults = (
        authors_directory.get(_normalize_author_key(name))
        or authors_directory.get(_canonical_author_key(name))
        or {}
    )
    record: dict[str, Any] = {"name": name}
    if "url" in overrides:
        record["url"] = _url(_string(overrides["url"], path, f"{field}.url"), path, f"{field}.url")
    elif "url" in defaults:
        record["url"] = defaults["url"]

    if "emphasis" in overrides:
        if type(overrides["emphasis"]) is not bool:
            raise BuildError(f"{path}: {field}.emphasis must be true or false")
        record["emphasis"] = overrides["emphasis"]
    elif "emphasis" in defaults:
        record["emphasis"] = defaults["emphasis"]
    return record


def _publication(path: Path, authors_directory: dict[str, dict[str, Any]]) -> dict[str, Any]:
    metadata, body = _front_matter(path)
    unknown = set(metadata) - PUBLICATION_FIELDS
    if unknown:
        raise BuildError(f"{path}: unknown publication field(s): {', '.join(sorted(unknown))}")
    publication: dict[str, Any] = {
        "title": _string(metadata.get("title"), path, "title", required=True),
    }
    # YAML reads an unquoted 2026-04-13 as a date; accept a quoted one too.
    published = metadata.get("date")
    try:
        if isinstance(published, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", published.strip()):
            published = date.fromisoformat(published.strip())
    except ValueError:
        pass
    if type(published) is not date:
        raise BuildError(f"{path}: date must be YYYY-MM-DD (the conference's first day)")
    publication["date"] = published.isoformat()
    authors = metadata.get("authors")
    if not isinstance(authors, list) or not authors:
        raise BuildError(f"{path}: authors must be a nonempty list of author names or records")
    publication["authors"] = [
        _resolve_author(author, path, f"authors[{index}]", authors_directory)
        for index, author in enumerate(authors)
    ]

    for field in TEXT_FIELDS:
        if field not in metadata:
            continue
        value = _string(metadata[field], path, field)
        publication[field] = _url(value, path, field) if field in URL_FIELDS else value
    if "keywords" in metadata:
        keywords = metadata["keywords"]
        if isinstance(keywords, str):
            publication["keywords"] = keywords.strip()
        elif isinstance(keywords, list):
            publication["keywords"] = [
                _string(keyword, path, f"keywords[{index}]", required=True)
                for index, keyword in enumerate(keywords)
            ]
        else:
            raise BuildError(f"{path}: keywords must be a string or list of strings")
    publication["abstract_html"] = _markdown().render(body).strip()
    return publication


def _publications(directory: Path, authors_directory: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    records = [
        _publication(path, authors_directory)
        for path in sorted(directory.rglob("*.md"))
    ]
    # Newest first; papers with the same date keep file-name order.
    records.sort(key=lambda record: record["date"], reverse=True)
    return records


def _attr(value: Any) -> str:
    return escapeHtml(str(value))


def _render_news_date(entry: dict[str, Any]) -> str:
    if entry["iso"] is None:
        return f'<i class="fa-solid fa-thumbtack news-pin" aria-hidden="true"></i>{escapeHtml(entry["date"])}'
    return f'<time datetime="{entry["iso"]}">{escapeHtml(entry["date"])}</time>'


def _render_news(entries: list[dict[str, Any]]) -> str:
    if not entries:
        return '<p class="content-status">No news yet.</p>'
    rows = []
    for index, entry in enumerate(entries):
        later = " is-later-page" if index >= NEWS_PER_PAGE else ""
        rows.append(
            f'<article class="news-row{later}">'
            f'<div class="news-date">{_render_news_date(entry)}</div>'
            f'<div class="news-text">{entry["text"]}</div>'
            "</article>"
        )
    return "\n".join(rows)


def _publication_categories(publication: dict[str, Any]) -> list[tuple[str, str]]:
    keywords = publication.get("keywords", [])
    if isinstance(keywords, str):
        keywords = keywords.split(",")
    categories: dict[str, str] = {}
    for keyword in keywords:
        label = keyword.strip()
        if not label:
            continue
        # Prefix keeps user keywords distinct from the built-in "all" filter;
        # percent-encoding keeps ids free of spaces for data-categories.
        normalized = " ".join(label.lower().split())
        categories.setdefault("keyword:" + quote(normalized, safe="-_.!~*'()"), label)
    return list(categories.items())


def _filter_order(path: Path) -> list[str]:
    """Keywords in the order their filter tabs should appear; [] when the file is absent."""
    if not path.exists():
        return []
    try:
        raw = yaml.load(_read(path), Loader=_MetadataLoader)
    except (yaml.YAMLError, ValueError) as exc:
        raise BuildError(f"{path}: invalid filter order: {exc}") from exc
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise BuildError(f"{path}: filter order must be a list of keywords")
    return [" ".join(_string(item, path, f"[{index}]", required=True).lower().split())
            for index, item in enumerate(raw)]


def _render_publication_filters(publications: list[dict[str, Any]], order: list[str] = ()) -> str:
    categories: dict[str, str] = {}
    for publication in publications:
        for category_id, label in _publication_categories(publication):
            categories.setdefault(category_id, label)
    # Keywords listed in contents/publication_filters.yaml come first, in that order;
    # the rest follow alphabetically.
    rank = {keyword: index for index, keyword in enumerate(order)}
    def position(item: tuple[str, str]) -> tuple[int, str]:
        label = " ".join(item[1].lower().split())
        return rank.get(label, len(rank)), item[1].casefold()
    filters = [("all", "All")] + sorted(categories.items(), key=position)
    return "".join(
        f'<button type="button" class="tab{" is-active" if category_id == "all" else ""}" '
        f'data-filter="{_attr(category_id)}" aria-pressed="{"true" if category_id == "all" else "false"}" '
        f'aria-controls="pub-list">{escapeHtml(label)}</button>'
        for category_id, label in filters
    )


def _render_authors(authors: list[dict[str, Any]]) -> str:
    rendered = []
    for author in authors:
        content = escapeHtml(author["name"])
        if author.get("url"):
            content = f'<a href="{_attr(author["url"])}" target="_blank" rel="noopener">{content}</a>'
        if author.get("emphasis"):
            content = f"<strong>{content}</strong>"
        rendered.append(content)
    return ", ".join(rendered)


def _render_publication(publication: dict[str, Any], index: int) -> str:
    title = escapeHtml(publication["title"])
    teaser = publication.get("teaser", "")
    media = ""
    if teaser:
        if VIDEO_EXTENSIONS.search(urlsplit(teaser).path):
            media = (
                f'<video class="pub-teaser" src="{_attr(teaser)}" aria-label="{title} teaser" '
                'autoplay muted loop playsinline preload="metadata"></video>'
            )
        else:
            media = f'<img src="{_attr(teaser)}" alt="{title}" loading="lazy" />'

    heading = (
        f'<a href="{_attr(publication["url"])}" target="_blank" rel="noopener">{title}</a>'
        if publication.get("url") else title
    )
    venue = publication.get("venue", "")
    venue_tag = ""
    if venue:
        short = publication.get("venue_short", "")
        tag_class = "tag-" + "-".join(short.lower().split()) if short else "tag-default"
        if publication.get("venue_url"):
            venue_tag = (
                f'<a class="venue-tag {_attr(tag_class)}" href="{_attr(publication["venue_url"])}" '
                f'target="_blank" rel="noopener">{escapeHtml(venue)}</a>'
            )
        else:
            venue_tag = f'<span class="venue-tag {_attr(tag_class)}">{escapeHtml(venue)}</span>'

    logo = ""
    if publication.get("venue_logo"):
        alt = _attr(venue + " logo")
        image = f'<img src="{_attr(publication["venue_logo"])}" alt="{alt}" />'
        if publication.get("venue_logo_dark"):
            # Both are lazy so the browser fetches only the one the theme shows.
            image = (
                f'<img class="venue-logo-light" src="{_attr(publication["venue_logo"])}" alt="{alt}" loading="lazy" />'
                f'<img class="venue-logo-dark" src="{_attr(publication["venue_logo_dark"])}" alt="{alt}" loading="lazy" />'
            )
        logo = f'<div class="pub-header-logo"><div class="pub-logo-surface">{image}</div></div>'

    links = []
    for key, label, icon in PUBLICATION_RESOURCES:
        href = publication.get(key)
        content = f'<i class="{icon}" aria-hidden="true"></i><span>{label}</span>'
        if href:
            links.append(f'<a href="{_attr(href)}" target="_blank" rel="noopener">{content}</a>')
        elif key == "pdf" and href == "":
            links.append(f'<button type="button" class="pub-link-placeholder" disabled>{content}</button>')

    abstract_id = f"pub-abstract-{index}"
    abstract_html = publication.get("abstract_html", "")
    toggle = abstract = ""
    if abstract_html:
        toggle = (
            f'<button type="button" class="pub-abstract-toggle" aria-expanded="false" aria-controls="{abstract_id}">'
            'Abstract <span class="pub-abstract-arrow" aria-hidden="true">▼</span></button>'
        )
        abstract = f'<div class="pub-abstract" id="{abstract_id}" hidden>{abstract_html}</div>'

    categories = " ".join(category_id for category_id, _ in _publication_categories(publication))
    return (
        f'<article class="pub-card{"" if teaser else " pub-card--no-teaser"}" data-categories="{_attr(categories)}">'
        f"{media}"
        '<div class="pub-body">'
        f'<h3 class="pub-title">{heading}</h3>'
        f'<div class="pub-header{"" if logo else " pub-header--no-logo"}">'
        '<div class="pub-header-main">'
        f'<div class="pub-meta">{venue_tag}</div>'
        f'<p class="pub-authors">{_render_authors(publication["authors"])}</p>'
        "</div>"
        f"{logo}"
        "</div>"
        "</div>"
        # Links and abstract sit outside .pub-body: the teaser centres on title, venue
        # and authors alone, and stays put when the abstract opens.
        '<div class="pub-links-row">'
        f'<div class="pub-links">{"".join(links)}</div>'
        f"{toggle}"
        "</div>"
        f"{abstract}"
        "</article>"
    )


def _render_publications(publications: list[dict[str, Any]]) -> str:
    if not publications:
        return '<p class="content-status">No publications yet.</p>'
    return "\n".join(_render_publication(publication, index) for index, publication in enumerate(publications))


MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def _last_commit_date(root: Path) -> date | None:
    """Date of the checked-out commit; None outside a git checkout."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "log", "-1", "--format=%cs"],
            capture_output=True, text=True, timeout=10, check=True,
        )
        return date.fromisoformat(result.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _render_footer(updated: date | None) -> str:
    # Derived from the commit, not the clock, so rebuilding the same commit
    # produces identical output.
    if updated is None:
        return "© Fengyan (Daniel) Lin"
    return (
        f"© {updated.year} Fengyan (Daniel) Lin · Last updated "
        f'<time datetime="{updated.isoformat()}">{MONTHS[updated.month - 1]} {updated.year}</time>'
    )


def _write_if_changed(path: Path, content: str) -> bool:
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=".build-", delete=False) as file:
            temporary = Path(file.name)
            file.write(content)
        temporary.chmod(0o644)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return True


def load_content(root: Path | str = ROOT) -> dict[str, Any]:
    """Parse and validate news and publications without writing anything.

    Every Markdown file in contents/publications is included. News follows file
    order; publications sort newest first by date.
    """
    root = Path(root).resolve()
    authors_directory = _authors_directory(root / "contents" / "authors.yaml")
    return {
        "news": _news(root / "contents" / "news.md"),
        "publications": _publications(root / "contents" / "publications", authors_directory),
    }


def build_site(root: Path | str = ROOT) -> list[Path]:
    """Validate all sources, generate index.html, and return changed paths.

    Validation errors raise BuildError before anything is written.
    """
    root = Path(root).resolve()
    template_path = root / "templates" / "index.html"
    template = _read(template_path)
    for name in (*SECTIONS, *LIST_PLACEHOLDERS):
        placeholder = "{{ " + name + " }}"
        if template.count(placeholder) != 1:
            raise BuildError(f"{template_path}: expected exactly one {placeholder} placeholder")
    rendered = {
        section: _markdown(
            bio=section == "bio",
            service=section == "service",
        ).render(
            _read(root / "contents" / f"{section}.md")
        ).strip()
        for section in SECTIONS
    }
    content = load_content(root)
    publications = content["publications"]
    rendered["news"] = _render_news(content["news"])
    rendered["news_per_page"] = str(NEWS_PER_PAGE)
    rendered["publication_filters"] = _render_publication_filters(
        publications, _filter_order(root / "contents" / "publication_filters.yaml")
    )
    rendered["publications"] = _render_publications(publications)
    rendered["footer"] = _render_footer(_last_commit_date(root))
    # Replace in one pass: literal placeholder-like text in content is content.
    names = "|".join(re.escape(name) for name in rendered)
    html = re.sub(r"\{\{ (" + names + r") \}\}", lambda match: rendered[match[1]], template)
    output = root / "index.html"
    return [output] if _write_if_changed(output, html) else []


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root (defaults to the script's repository)")
    args = parser.parse_args()
    try:
        changed = build_site(args.root)
    except (BuildError, OSError) as exc:
        parser.exit(1, f"Build failed: {exc}\n")
    print(f"Build complete: {len(changed)} file(s) updated.")


if __name__ == "__main__":
    main()
