"""Site tests. Run:  python -m unittest discover -s tests -v   (standard library only; Node optional for calculator test)"""
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build  # noqa: E402

# The owner's affiliate URL, copied verbatim from the original prototype. Must never change.
AFFILIATE_URL = "https://systeme.io/?sa=sa02874007874e62bf189e3978792678ed4bc15119"
SITE = "https://example.test/stackpilot"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.assets, self.h1, self.title, self.meta, self.canon = [], [], 0, "", {}, None
        self.lang, self._t, self.ld = None, False, []
        self._ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        if tag == "a":
            self.links.append(a)
        if tag in ("link", "script", "img") and (a.get("href") or a.get("src")):
            if tag == "link" and a.get("rel") in ("canonical", "alternate"):
                if a.get("rel") == "canonical":
                    self.canon = a["href"]
            else:
                self.assets.append(a.get("href") or a.get("src"))
        if tag == "h1":
            self.h1 += 1
        if tag == "title":
            self._t = True
        if tag == "meta" and a.get("name"):
            self.meta[a["name"]] = a.get("content", "")
        if tag == "script" and a.get("type") == "application/ld+json":
            self._ld = True

    def handle_endtag(self, tag):
        if tag == "title":
            self._t = False
        if tag == "script":
            self._ld = False

    def handle_data(self, data):
        if self._t:
            self.title += data
        if self._ld:
            self.ld.append(data)


def parse(path):
    p = Page()
    p.feed(Path(path).read_text("utf-8"))
    return p


def html_files(out):
    return sorted(out.rglob("*.html"))


class BuildCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        os.environ["SITE_URL"] = SITE
        cls.early = build.build(cls.tmp / "early", dt.date(2026, 11, 27), quiet=True)
        cls.late = build.build(cls.tmp / "late", dt.date(2026, 12, 16), quiet=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        os.environ.pop("SITE_URL", None)


class TestAffiliate(BuildCase):
    def test_config_url_is_exact(self):
        cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
        self.assertEqual(cfg["affiliate_url"], AFFILIATE_URL)

    def test_every_affiliate_link_is_exact_and_marked(self):
        found = 0
        for out in (self.early["out"], self.late["out"]):
            for f in html_files(out):
                for a in parse(f).links:
                    href = a.get("href", "")
                    if "systeme.io" in href and href != "https://systeme.io/pricing":
                        found += 1
                        self.assertEqual(href, AFFILIATE_URL, "%s has a modified affiliate URL" % f)
                        self.assertIn("sponsored", a.get("rel", ""), f)
                        self.assertIn("noopener", a.get("rel", ""), f)
        self.assertGreater(found, 10)

    def test_every_page_has_disclosure(self):
        for f in html_files(self.late["out"]):
            self.assertIn("Affiliate disclosure", f.read_text("utf-8"), f)

    def test_home_keeps_prototype_cta_and_disclosure_text(self):
        text = (self.early["out"] / "index.html").read_text("utf-8")
        self.assertIn("Explore Systeme.io", text)
        self.assertIn("We may earn a commission if you sign up or purchase through our partner links.", text)


class TestSeo(BuildCase):
    def test_head_elements(self):
        for f in html_files(self.late["out"]):
            p = parse(f)
            self.assertEqual(p.lang, "en", f)
            self.assertTrue(0 < len(p.title.strip()) <= 70, "%s title length %d" % (f, len(p.title)))
            d = p.meta.get("description", "")
            self.assertTrue(f.name == "404.html" or 50 <= len(d) <= 170, "%s description length %d" % (f, len(d)))
            self.assertIn("viewport", p.meta, f)
            self.assertTrue(p.canon and p.canon.startswith(SITE), f)
            if f.name != "404.html":
                self.assertEqual(p.h1, 1, "%s has %d h1" % (f, p.h1))

    def test_titles_unique(self):
        titles = [parse(f).title.strip() for f in html_files(self.late["out"])]
        self.assertEqual(len(titles), len(set(titles)))

    def test_json_ld_valid(self):
        for f in html_files(self.late["out"]):
            for blob in parse(f).ld:
                json.loads(blob)

    def test_sitemap_robots_feed(self):
        out = self.late["out"]
        urls = [e.text for e in ET.parse(out / "sitemap.xml").getroot().iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertTrue(all(u.startswith(SITE + "/") for u in urls))
        self.assertIn(SITE + "/", urls)
        self.assertEqual(len(urls), len(set(urls)))
        self.assertIn("Sitemap: %s/sitemap.xml" % SITE, (out / "robots.txt").read_text())
        items = ET.parse(out / "feed.xml").getroot().findall("./channel/item")
        self.assertEqual(len(items), 8)
        self.assertNotIn("404", "".join(urls))


class TestLinks(BuildCase):
    def check(self, out):
        base = "/stackpilot"
        missing = []
        for f in html_files(out):
            p = parse(f)
            for target in [a.get("href", "") for a in p.links] + p.assets:
                if not target or target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                self.assertTrue(target.startswith(base + "/"), "%s: link outside base: %s" % (f, target))
                rel = target[len(base):].split("#")[0].split("?")[0].lstrip("/")
                path = out / rel
                if path.is_dir():
                    path = path / "index.html"
                if not path.exists():
                    missing.append((f.name, target))
        self.assertEqual(missing, [])

    def test_no_broken_internal_links_early(self):
        self.check(self.early["out"])

    def test_no_broken_internal_links_late(self):
        self.check(self.late["out"])


class TestScheduling(BuildCase):
    def test_future_posts_not_published(self):
        self.assertEqual(len(self.early["posts"]), 3)
        self.assertEqual(len(self.early["scheduled"]), 5)
        for p in self.early["scheduled"]:
            self.assertFalse((self.early["out"] / "guides" / p["slug"]).exists())
            for name in ("sitemap.xml", "feed.xml"):
                self.assertNotIn(p["slug"], (self.early["out"] / name).read_text())

    def test_posts_appear_when_due(self):
        self.assertEqual(len(self.late["posts"]), 8)
        self.assertEqual(len(self.late["scheduled"]), 0)
        self.assertTrue(self.late["warning"])
        for p in self.late["posts"]:
            self.assertTrue((self.late["out"] / "guides" / p["slug"] / "index.html").exists())

    def test_post_published_on_exact_date(self):
        day = dt.date(2026, 12, 1)
        r = build.build(self.tmp / "d1", day, quiet=True)
        self.assertIn("email-consent-and-unsubscribe-basics", [p["slug"] for p in r["posts"]])
        r = build.build(self.tmp / "d0", day - dt.timedelta(days=1), quiet=True)
        self.assertNotIn("email-consent-and-unsubscribe-basics", [p["slug"] for p in r["posts"]])

    def test_links_to_unpublished_guides_become_text_then_links(self):
        slug = "/stackpilot/guides/landing-page-checklist/"
        early = (self.early["out"] / "guides/simple-sales-workflow-for-independent-businesses/index.html").read_text()
        late = (self.late["out"] / "guides/simple-sales-workflow-for-independent-businesses/index.html").read_text()
        self.assertNotIn(slug, early)
        self.assertIn(slug, late)


class TestContent(BuildCase):
    def test_no_fabricated_claims(self):
        banned = [r"\bI earned\b", r"\bwe earned\b", r"\bmade \$\d", r"\d\s*stars?\b", "★", r"\bcustomers say\b",
                  r"\btestimonial from\b", r"\bguaranteed (income|results)\b"]
        text = "\n".join(p.read_text("utf-8") for p in (ROOT / "content").rglob("*.md"))
        for pat in banned:
            self.assertIsNone(re.search(pat, text, re.I), pat)

    def test_no_placeholder_text(self):
        for f in html_files(self.late["out"]):
            t = re.sub(r"<script.*?</script>", "", f.read_text("utf-8"), flags=re.S)
            for bad in ("TODO", "FIXME", "lorem ipsum", "\\u2019", "\\u00b7", "{{", "}}"):
                self.assertNotIn(bad, t, "%s contains %r" % (f, bad))

    def test_posts_have_substance(self):
        for p in self.late["posts"]:
            self.assertGreater(p["words"], 250, p["slug"])

    def test_no_third_party_requests(self):
        for f in html_files(self.late["out"]):
            for a in parse(f).assets:
                self.assertFalse(a.startswith("http"), "%s loads external asset %s" % (f, a))


class TestMarkdown(unittest.TestCase):
    def setUp(self):
        os.environ["SITE_URL"] = SITE
        self.r = build.Renderer(build.load_config(), hidden={"later"})

    def tearDown(self):
        os.environ.pop("SITE_URL", None)

    def test_inline(self):
        self.assertEqual(self.r.inline("a **b** *c* `d`"), "a <strong>b</strong> <em>c</em> <code>d</code>")

    def test_aff_token(self):
        h = self.r.inline("[go](aff)")
        self.assertIn('href="%s"' % AFFILIATE_URL, h)
        self.assertIn("sponsored", h)

    def test_internal_and_external_links(self):
        self.assertIn('href="/stackpilot/about/"', self.r.inline("[x](/about/)"))
        self.assertIn('rel="noopener"', self.r.inline("[x](https://example.com/)"))
        self.assertEqual(self.r.inline("[plain](/guides/later/)"), "plain")

    def test_blocks(self):
        h = self.r.render("## Title\n\ntext one\ntext two\n\n- a\n- b\n\n1. x\n2. y\n\n| h1 | h2 |\n|---|---|\n| c1 | c2 |\n\n{{cta}}")
        for frag in ('<h2 id="title">', "<p>text one text two</p>", "<ul><li>a</li><li>b</li></ul>",
                     "<ol><li>x</li><li>y</li></ol>", '<th scope="col">h1</th>', "<td>c2</td>", "cta-box"):
            self.assertIn(frag, h)

    def test_html_is_escaped(self):
        self.assertNotIn("<script>", self.r.render("<script>alert(1)</script>"))


class TestCalculator(unittest.TestCase):
    def test_node_calculator(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node not installed")
        r = subprocess.run([node, str(ROOT / "tests" / "calc_test.js")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()


class TestSocialPayloads(unittest.TestCase):
    def test_payloads(self):
        os.environ["SITE_URL"] = SITE
        try:
            sys.path.insert(0, str(ROOT / "scripts"))
            import post_social
            cfg = build.load_config()
            post = build.load_posts()[0]
            url = post_social.guide_url(cfg, post)
            self.assertTrue(url.startswith(SITE + "/guides/"))
            rec = post_social.bluesky_record(post, url)
            self.assertEqual(rec["embed"]["external"]["uri"], url)
            self.assertLessEqual(len(rec["text"]), 300)
            self.assertNotIn("systeme.io", json.dumps(rec))  # never post the affiliate link directly
            self.assertIn(url, post_social.mastodon_form(post, url)["status"])
        finally:
            os.environ.pop("SITE_URL", None)
