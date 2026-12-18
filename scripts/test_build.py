"""Content-contract tests: python3 -m unittest discover -s scripts -p 'test_*.py'."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build import BuildError, build_site, load_content


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.write("templates/index.html", "<article>{{ bio }}</article>\n<section>{{ service }}</section>\n<aside>{{ miscellaneous }}</aside>\n<div id=\"news-list\" data-per-page=\"{{ news_per_page }}\">{{ news }}</div>\n<nav>{{ publication_filters }}</nav>\n<div id=\"pub-list\">{{ publications }}</div>\n<footer>{{ footer }}</footer>\n")
        self.write("contents/bio.md", "Hello **world**.")
        self.write("contents/service.md", "## Reviewer\n\nACM CHI 2027")
        self.write("contents/miscellaneous.md", "I play *piano*.")
        self.write("contents/news.md", "## Pinned 📌\n\nWelcome.\n\n## 2026-08-21\n\nStarted!")

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def publication(self, name="paper.md", *, body="My **abstract**.", **overrides):
        metadata = {"title": "A paper", "date": "2026-01-01", "authors": [{"name": "Ada Example", "emphasis": True}]}
        metadata.update(overrides)
        return self.write("contents/publications/" + name, "---\n" + yaml.safe_dump(metadata, sort_keys=False) + "---\n\n" + body)

    def news(self):
        return load_content(self.root)["news"]

    def publications(self):
        return load_content(self.root)["publications"]

    def test_markdown_sections_preserve_hooks_and_escape_raw_html(self):
        self.write("contents/bio.md", '[Advisor](https://example.org/ "advisor"), [Hong Kong University](https://hkust.edu.hk/ "hkust"), **Education (AI4Ed)**, **HCI**, and [Lab](HTTPS://EXAMPLE.ORG/lab).\n\n<script>alert(1)</script>\n\n[unsafe](javascript:alert(1))')
        self.publication(body="My **abstract** on **Education (AI4Ed)**.")
        build_site(self.root)
        html = (self.root / "index.html").read_text()
        self.assertIn('class="blue-link" target="_blank" rel="noopener">Advisor</a>', html)
        self.assertIn(
            'class="school-link school-link-hkust" target="_blank" rel="noopener">'
            '<span class="school-link-lead"><span class="school-link-icon" aria-hidden="true"></span>'
            '<span class="school-link-text">Hong</span></span>'
            '<span class="school-link-text"> Kong University</span></a>',
            html,
        )
        self.assertIn(
            '<strong class="domain-badge domain-badge-ai4ed">'
            '<span class="domain-badge-lead"><span class="domain-badge-icon" aria-hidden="true"></span>Education</span> '
            '<span class="domain-badge-code">(AI4Ed)</span>'
            '</strong>',
            html,
        )
        self.assertIn("<strong>HCI</strong>", html)
        self.assertNotIn('title="advisor"', html)
        self.assertNotIn('title="hkust"', html)
        self.assertIn('<a href="HTTPS://EXAMPLE.ORG/lab" target="_blank" rel="noopener">Lab</a>', html)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html)
        self.assertNotIn('<script>', html)
        self.assertNotIn('href="javascript:', html)
        self.assertIn('<h3 class="service-heading"><span class="section-marker" aria-hidden="true">##</span> Reviewer</h3>', html)
        self.assertIn('<div class="news-date"><i class="fa-solid fa-thumbtack news-pin" aria-hidden="true"></i>Pinned</div>', html)
        self.assertIn('<p class="service-venue">ACM CHI 2027</p>', html)
        self.assertIn('<p>I play <em>piano</em>.</p>', html)
        self.assertEqual(
            self.publications()[0]["abstract_html"],
            "<p>My <strong>abstract</strong> on <strong>Education (AI4Ed)</strong>.</p>",
        )

    def test_placeholder_text_in_content_is_not_replaced(self):
        self.write("contents/bio.md", "Literal {{ service }}")
        build_site(self.root)
        self.assertIn("Literal {{ service }}", (self.root / "index.html").read_text())

    def test_news_dates_order_markdown_and_code_fences(self):
        self.write("contents/news.md", "## 2026-08-21\n\nFirst **news**.\n\n```text\n## This is code\n```\n\n## Pinned 📌\n\n[Welcome](https://example.org/).\n\n## 2024-02-29\n\nLeap day.")
        build_site(self.root)
        news = self.news()
        self.assertEqual([item["date"] for item in news], ["Aug 21, 2026", "Pinned", "Feb 29, 2024"])
        self.assertIn("<strong>news</strong>", news[0]["text"])
        self.assertIn("## This is code", news[0]["text"])
        self.assertIn('rel="noopener"', news[1]["text"])

    def test_news_reference_links_are_shared_across_entries(self):
        self.write("contents/news.md", "[top]: https://example.org/top\n\n## 2026-08-21\n\nRead [paper][bottom] and [top].\n\n## Pinned 📌\n\nAlso read [paper][bottom].\n\n[bottom]: https://example.org/paper\n")
        build_site(self.root)
        first, second = self.news()
        self.assertIn('href="https://example.org/top"', first["text"])
        for entry in (first, second):
            self.assertIn('<a href="https://example.org/paper" target="_blank" rel="noopener">paper</a>', entry["text"])

    def test_news_unicode_line_separators_do_not_change_entry_boundaries(self):
        self.write("contents/news.md", "## 2026-08-21\n\nA\u2028B\u0085C\n\n## 2026-07-01\n\nNext entry.")
        build_site(self.root)
        first, second = self.news()
        self.assertEqual(first["text"], "<p>A\u2028B\u0085C</p>")
        self.assertEqual(second["text"], "<p>Next entry.</p>")

    def test_publication_discovery_years_resources_and_arbitrary_keywords(self):
        self.publication("z.md", title="2026 paper")
        self.publication("b.md", title="Resource paper", keywords=["Education", "Robotics & Art"], pdf="/pdf/paper.pdf", code="https://example.org/code", authors=[{"name": "Ada", "url": "https://example.org/", "emphasis": False}])
        self.publication("nested/c.md", title="Nested paper", date="2025-06-01")
        self.publication("newer.md", title="Newest", date="2027-03-01", keywords="Visual Analytics, An entirely new category")
        self.publication("_paper.md", title="Underscore filename")
        self.publication("_collection/paper.md", title="Underscore directory")
        build_site(self.root)
        publications = self.publications()
        self.assertEqual([paper["date"][:4] for paper in publications], ["2027", "2026", "2026", "2026", "2026", "2025"])
        self.assertEqual({paper["title"] for paper in publications}, {"Newest", "2026 paper", "Resource paper", "Nested paper", "Underscore filename", "Underscore directory"})
        self.assertEqual(publications[0]["keywords"], "Visual Analytics, An entirely new category")
        paper = next(paper for paper in publications if paper["title"] == "Resource paper")
        self.assertEqual(paper["keywords"], ["Education", "Robotics & Art"])
        self.assertEqual(paper["pdf"], "/pdf/paper.pdf")
        self.assertEqual(paper["code"], "https://example.org/code")
        self.assertNotIn("video", paper)
        self.assertEqual(paper["authors"][0]["emphasis"], False)
        self.assertEqual(paper["abstract_html"], "<p>My <strong>abstract</strong>.</p>")
        self.assertNotIn("abstract", paper)

    def test_date_orders_papers_within_a_year(self):
        self.publication("a.md", title="New Year 2026")
        self.publication("b.md", title="March 2026", date="2026-03-02")
        self.publication("c.md", title="October 2026", date="2026-10-20")
        self.write("contents/publications/d.md", "---\ntitle: January 2027\ndate: 2027-01-05\nauthors: [Ada]\n---\n")
        build_site(self.root)
        self.assertEqual(
            [paper["title"] for paper in self.publications()],
            ["January 2027", "October 2026", "March 2026", "New Year 2026"],
        )
        html = self.html()
        self.assertLess(html.index("October 2026"), html.index("March 2026"))

    def test_generic_venue_fields_and_optional_venue(self):
        self.publication("journal.md", title="Journal paper", venue="IEEE Transactions on Visualization and Computer Graphics", venue_short="TVCG", venue_logo="/images/tvcg.png", venue_url="https://example.org/journal")
        self.publication("no-venue.md", title="Preprint")
        self.publication("empty-venue.md", title="Empty venue", venue=" ")
        self.publication("conference.md", title="Conference paper", venue="CHI 2026", venue_short="CHI", venue_logo="/images/chi.png", venue_url="https://example.org/chi")
        build_site(self.root)
        publications = {paper["title"]: paper for paper in self.publications()}
        journal = publications["Journal paper"]
        self.assertEqual(journal["venue"], "IEEE Transactions on Visualization and Computer Graphics")
        self.assertEqual(journal["venue_short"], "TVCG")
        self.assertEqual(journal["venue_logo"], "/images/tvcg.png")
        self.assertEqual(journal["venue_url"], "https://example.org/journal")
        self.assertNotIn("venue", publications["Preprint"])
        self.assertEqual(publications["Empty venue"]["venue"], "")
        self.assertEqual(publications["Conference paper"]["venue_short"], "CHI")

    def html(self):
        return (self.root / "index.html").read_text(encoding="utf-8")

    def test_news_rows_are_rendered_with_later_pages_marked(self):
        self.write("contents/news.md", "\n\n".join(f"## 2026-01-{day:02d}\n\nNews <{day}> **bold**" for day in range(1, 6)))
        build_site(self.root)
        html = self.html()
        self.assertIn('data-per-page="3"', html)
        self.assertEqual(html.count('<article class="news-row">'), 3)
        self.assertEqual(html.count('<article class="news-row is-later-page">'), 2)
        self.assertIn('<div class="news-date"><time datetime="2026-01-01">Jan 1, 2026</time></div><div class="news-text"><p>News &lt;1&gt; <strong>bold</strong></p></div>', html)

    def test_publication_cards_escape_metadata_and_render_resources(self):
        self.publication(
            title='Title <img src=x> & "quoted"', venue="CHI 2026", venue_short="CHI", venue_logo="/images/chi.png",
            venue_url="https://chi.example.org/", teaser="/images/paper.png", pdf='/pdf/paper.pdf?title="quoted"&page=1',
            url="https://example.org/paper?q=a&b=c", keywords=["Human AI", " HUMAN   AI ", 'Art & "HCI"'],
            authors=[{"name": "Ada <Example>", "url": 'https://example.org/?q="Ada"&x=1', "emphasis": True}, "Bob"],
        )
        build_site(self.root)
        html = self.html()
        self.assertIn('<a class="venue-tag tag-chi" href="https://chi.example.org/" target="_blank" rel="noopener">CHI 2026</a>', html)
        self.assertIn('<div class="pub-logo-surface"><img src="/images/chi.png" alt="CHI 2026 logo" /></div>', html)
        self.assertIn('<img src="/images/paper.png" alt="Title &lt;img src=x&gt; &amp; &quot;quoted&quot;" loading="lazy" />', html)
        self.assertIn('href="/pdf/paper.pdf?title=&quot;quoted&quot;&amp;page=1"', html)
        self.assertIn('<a href="https://example.org/paper?q=a&amp;b=c" target="_blank" rel="noopener">Title &lt;img src=x&gt;', html)
        self.assertIn('<strong><a href="https://example.org/?q=&quot;Ada&quot;&amp;x=1" target="_blank" rel="noopener">Ada &lt;Example&gt;</a></strong>, Bob', html)
        self.assertIn('data-categories="keyword:human%20ai keyword:art%20%26%20%22hci%22"', html)
        self.assertIn('data-filter="keyword:human%20ai" aria-pressed="false" aria-controls="pub-list">Human AI</button>', html)
        self.assertIn('Art &amp; &quot;HCI&quot;</button>', html)
        self.assertIn('class="tab is-active" data-filter="all" aria-pressed="true"', html)
        self.assertIn('aria-controls="pub-abstract-0"', html)
        self.assertIn('</button></div><div class="pub-abstract" id="pub-abstract-0" hidden><p>My <strong>abstract</strong>.</p></div></article>', html)
        self.assertNotIn("pub-card--no-teaser", html)
        self.assertNotIn("<script", html)

    def test_publication_cards_omit_optional_parts(self):
        self.publication("journal.md", title="Journal article", venue="Example Journal", venue_short="EJ", body="")
        build_site(self.root)
        html = self.html()
        self.assertIn('<article class="pub-card pub-card--no-teaser" data-categories="">', html)
        self.assertIn("pub-header--no-logo", html)
        self.assertIn("Example Journal", html)
        self.assertNotIn("pub-abstract", html)
        self.assertNotIn("<img", html)
        self.assertNotIn("pub-link-placeholder", html)

    def test_video_teasers_and_pending_pdf(self):
        self.publication(teaser="/images/demo.MP4?quality=high&version=2", video="https://example.org/paper-video", pdf="", code="")
        build_site(self.root)
        html = self.html()
        self.assertIn('<video class="pub-teaser" src="/images/demo.MP4?quality=high&amp;version=2" aria-label="A paper teaser" autoplay muted loop playsinline preload="metadata"></video>', html)
        self.assertIn('<button type="button" class="pub-link-placeholder" disabled><i class="fa-solid fa-file-pdf" aria-hidden="true"></i><span>PDF</span></button>', html)
        self.assertIn('href="https://example.org/paper-video"', html)
        self.assertNotIn("<span>Code</span>", html)
        self.assertNotIn(" controls", html)

    def test_empty_lists_render_status_messages(self):
        self.write("contents/news.md", "")
        build_site(self.root)
        html = self.html()
        self.assertIn('<p class="content-status">No news yet.</p>', html)
        self.assertIn('<p class="content-status">No publications yet.</p>', html)
        self.assertIn('<button type="button" class="tab is-active" data-filter="all"', html)

    def test_missing_or_empty_publication_directory_is_valid(self):
        build_site(self.root)
        self.assertEqual(self.publications(), [])
        (self.root / "contents" / "publications").mkdir()
        self.assertEqual(build_site(self.root), [])
        self.write("contents/news.md", "")
        build_site(self.root)
        self.assertEqual(self.news(), [])

    def test_invalid_metadata_has_filename_and_field(self):
        cases = [
            ({"title": ""}, "title"),
            ({"date": None}, "date"),
            ({"date": True}, "date"),
            ({"date": 2026}, "date"),
            ({"year": 2026}, "unknown publication field(s): year"),
            ({"date": "2026-13-01"}, "date"),
            ({"date": "April 2026"}, "date"),
            ({"date": 20260413}, "date"),
            ({"authors": []}, "authors"),
            ({"authors": [123]}, "authors[0]"),
            ({"authors": ["   "]}, "authors[0]"),
            ({"authors": [{"name": ""}]}, "authors[0].name"),
            ({"authors": [{"name": "Ada", "emphasis": "yes"}]}, "emphasis"),
            ({"keywords": ["HCI", 5]}, "keywords[1]"),
            ({"keywords": False}, "keywords"),
            ({"pdf": ["paper.pdf"]}, "pdf"),
            ({"teaser": None}, "teaser"),
            ({"order": 1}, "unknown publication field(s): order"),
            ({"url": "javascript:alert(1)"}, "url"),
            ({"venue": "CHI", "venu": "CHI"}, "venu"),
            ({"venue": []}, "venue"),
            ({"venue_short": False}, "venue_short"),
            ({"venue_logo": 5}, "venue_logo"),
            ({"venue_url": "javascript:alert(1)"}, "venue_url"),
        ]
        for overrides, field in cases:
            with self.subTest(overrides=overrides):
                path = self.publication(**overrides)
                with self.assertRaises(BuildError) as error:
                    build_site(self.root)
                self.assertIn(str(path), str(error.exception))
                self.assertIn(field, str(error.exception))

    def test_front_matter_errors(self):
        for source, message in [
            ("title: No delimiters", "metadata between ---"),
            ("---\ntitle: Missing end", "closing ---"),
            ("---\n- not a mapping\n---", "mapping"),
            ("---\ntitle: A\ntitle: B\n---", "duplicate"),
            ("---\ntitle: [invalid\n---", "invalid publication metadata"),
        ]:
            with self.subTest(source=source):
                path = self.write("contents/publications/bad.md", source)
                with self.assertRaises(BuildError) as error:
                    build_site(self.root)
                self.assertIn(str(path), str(error.exception))
                self.assertIn(message, str(error.exception))

    def test_indented_yaml_delimiter_stays_inside_block_scalar(self):
        self.write("contents/publications/multiline.md", "---\ntitle: |\n  A multiline title\n  ---\n  continued\ndate: 2026-01-01\nauthors:\n  - name: Ada\n---\n\nThe actual abstract.")
        build_site(self.root)
        paper = self.publications()[0]
        self.assertEqual(paper["title"], "A multiline title\n---\ncontinued")
        self.assertEqual(paper["abstract_html"], "<p>The actual abstract.</p>")

    def test_invalid_news_dates_preamble_and_empty_entry(self):
        for source in ["## 2026-02-29\n\nInvalid", "## 26/8/21\n\nInvalid", "Preface\n\n## 2026-08-21\n\nNews", "## 2026-08-21\n\n", "## 2026-08-21\n\n[unused]: https://example.org/"]:
            with self.subTest(source=source):
                path = self.write("contents/news.md", source)
                with self.assertRaises(BuildError) as error:
                    build_site(self.root)
                self.assertIn(str(path), str(error.exception))

    def test_invalid_input_leaves_all_existing_outputs_untouched(self):
        self.publication()
        build_site(self.root)
        output = self.root / "index.html"
        before = (output.read_bytes(), output.stat().st_mtime_ns)
        self.write("contents/bio.md", "A valid edit that must not be written yet.")
        self.publication(date="not a date")
        with self.assertRaises(BuildError):
            build_site(self.root)
        self.assertEqual(before, (output.read_bytes(), output.stat().st_mtime_ns))

    def test_writes_only_changed_outputs(self):
        self.publication()
        output = self.root / "index.html"
        self.assertEqual(build_site(self.root), [output])
        mtime = output.stat().st_mtime_ns
        self.assertEqual(build_site(self.root), [])
        self.assertEqual(output.stat().st_mtime_ns, mtime)
        self.write("contents/bio.md", "Updated bio.")
        self.assertEqual(build_site(self.root), [output])
        self.assertFalse((self.root / "data").exists())

    def test_authors_directory_auto_links_strips_role_markers_and_allows_overrides(self):
        self.write(
            "contents/authors.yaml",
            'Fengyan Lin:\n  emphasis: true\nYong Wang: "https://yong-wang.org/"\n',
        )
        self.publication(
            "iui.md",
            title="Corresponding paper",
            date="2027-02-08",
            authors=["Fengyan Lin†", "Unlisted Coauthor", "Yong Wang*"],
        )
        self.publication(
            "chi.md",
            title="Coauthor paper",
            date="2026-04-13",
            authors=[
                "Fengyan Lin",
                "Yong Wang",
                {"name": "Yong Wang*", "url": "https://override.example.org/"},
            ],
        )
        build_site(self.root)
        first, second = self.publications()
        self.assertEqual(
            first["authors"],
            [
                {"name": "Fengyan Lin†", "emphasis": True},
                {"name": "Unlisted Coauthor"},
                {"name": "Yong Wang*", "url": "https://yong-wang.org/"},
            ],
        )
        self.assertEqual(
            second["authors"],
            [
                {"name": "Fengyan Lin", "emphasis": True},
                {"name": "Yong Wang", "url": "https://yong-wang.org/"},
                {"name": "Yong Wang*", "url": "https://override.example.org/"},
            ],
        )

    def test_invalid_authors_directory_is_rejected(self):
        self.publication()
        for source, expected in [
            ("- not a mapping\n", "map author names"),
            ('Yong Wang*: "https://yong-wang.org/"\n', "role markers"),
            ('Yong Wang: "javascript:alert(1)"\n', "Yong Wang.url"),
            ('Fengyan Lin:\n  emphasis: "yes"\n', "Fengyan Lin.emphasis"),
            ('Fengyan Lin:\n  unknown: true\n', "unknown Fengyan Lin field"),
            ('Yong Wang: "https://a.example.org/"\n"Yong  Wang": "https://b.example.org/"\n', "duplicate author"),
        ]:
            with self.subTest(source=source):
                path = self.write("contents/authors.yaml", source)
                with self.assertRaises(BuildError) as error:
                    build_site(self.root)
                self.assertIn(str(path), str(error.exception))
                self.assertIn(expected, str(error.exception))

    def test_footer_uses_the_commit_date_or_omits_it(self):
        import build
        from datetime import date
        self.assertEqual(build._render_footer(None), "© Fengyan (Daniel) Lin")
        self.assertEqual(
            build._render_footer(date(2026, 12, 13)),
            '© 2026 Fengyan (Daniel) Lin · Last updated <time datetime="2026-12-13">Dec 2026</time>',
        )
        build_site(self.root)  # a temporary directory is not a git checkout
        self.assertIn("<footer>© Fengyan (Daniel) Lin</footer>", self.html())

    def test_dark_venue_logo_is_optional(self):
        self.publication("plain.md", title="Plain", venue="IUI 2027", venue_logo="/images/iui.png")
        self.publication("themed.md", title="Themed", venue="CHI 2026", venue_logo="/images/chi.png",
                         venue_logo_dark="/images/chi-dark.png")
        build_site(self.root)
        html = self.html()
        self.assertIn('<img src="/images/iui.png" alt="IUI 2027 logo" />', html)
        self.assertIn('class="venue-logo-light" src="/images/chi.png"', html)
        self.assertIn('class="venue-logo-dark" src="/images/chi-dark.png"', html)

    def test_filter_order_file_sets_tab_order(self):
        self.publication("a.md", title="A", keywords="Education, HCI")
        self.publication("b.md", title="B", keywords="Visualization")
        self.publication("c.md", title="C", keywords="Art")
        self.write("contents/publication_filters.yaml", "- hci\n- Education\n")
        build_site(self.root)
        html = self.html()
        labels = [html.index(f">{label}</button>") for label in ("All", "HCI", "Education", "Art", "Visualization")]
        self.assertEqual(labels, sorted(labels))

    def test_filter_order_must_be_a_list(self):
        self.publication("a.md", title="A", keywords="HCI")
        self.write("contents/publication_filters.yaml", "HCI: 1\n")
        with self.assertRaisesRegex(BuildError, "must be a list"):
            build_site(self.root)

    def test_news_emoji_never_starts_a_line(self):
        import build
        keep = build._keep_emoji_with_text
        self.assertEqual(keep("co-authors! 🎉 Next"), "co-authors!\u00a0🎉 Next")
        self.assertEqual(keep("<strong>Done</strong> ✊🏻"), "<strong>Done</strong>\u00a0✊🏻")
        self.assertEqual(keep("a b"), "a b")

    def test_pinned_heading_ignores_case_and_keeps_spelling(self):
        self.write("contents/news.md", "## PINNED 📌\n\nWelcome.")
        build_site(self.root)
        self.assertIn('aria-hidden="true"></i>PINNED</div>', self.html())

    def test_bad_template_does_not_produce_outputs(self):
        self.write("templates/index.html", "{{ bio }} {{ service }} {{ bio }}")
        with self.assertRaisesRegex(BuildError, "exactly one"):
            build_site(self.root)
        self.assertFalse((self.root / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
