#!/usr/bin/env python3
"""StackPilot static site generator. Standard library only, no network access.

Usage:  python build.py            # builds ./public
Env:    SITE_URL     full site URL (otherwise derived from the host or GitHub repo)
        BUILD_DATE   YYYY-MM-DD, overrides "today" (posts dated later stay unpublished)
        OUT_DIR      output directory (default: public)
"""
import datetime as dt
import html
import json
import os
import re
import shutil
import sys
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
AFF_REL = "sponsored nofollow noopener"
EXT_REL = "noopener"


# ---------------------------------------------------------------- config
def load_config():
    cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
    url = os.environ.get("SITE_URL") or cfg.get("site_url") or os.environ.get("URL") or os.environ.get("CF_PAGES_URL") or ""
    if not url and os.environ.get("GITHUB_REPOSITORY"):
        owner, repo = os.environ["GITHUB_REPOSITORY"].split("/", 1)
        if repo.lower() == owner.lower() + ".github.io":
            url = "https://" + repo.lower()
        else:
            url = "https://%s.github.io/%s" % (owner.lower(), repo)
    cfg["site_url"] = (url or "http://localhost:8000").rstrip("/")
    cfg["base"] = urlparse(cfg["site_url"]).path.rstrip("/")
    return cfg


def today():
    env = os.environ.get("BUILD_DATE")
    if env:
        return dt.date.fromisoformat(env)
    return dt.datetime.now(dt.timezone.utc).date()


# ---------------------------------------------------------------- markdown
def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "section"


class Renderer:
    def __init__(self, cfg, hidden=()):
        self.cfg = cfg
        self.hidden = set(hidden)

    def href(self, h):
        h = h.strip()
        if h == "aff":
            return self.cfg["affiliate_url"], AFF_REL, True
        if h.startswith("/"):
            return self.cfg["base"] + h, None, False
        return h, EXT_REL, False

    def inline(self, s):
        s = html.escape(s, quote=True)
        codes = []

        def stash(m):
            codes.append("<code>%s</code>" % m.group(1))
            return "\x00%d\x00" % (len(codes) - 1)

        s = re.sub(r"`([^`]+)`", stash, s)

        def link(m):
            text, target = m.group(1), m.group(2)
            raw = html.unescape(target)
            m2 = re.match(r"^/guides/([a-z0-9-]+)/$", raw)
            if m2 and m2.group(1) in self.hidden:
                return text  # guide not published yet: no dead link
            href, rel, is_aff = self.href(raw)
            attrs = 'href="%s"' % html.escape(href, quote=True)
            if rel:
                attrs += ' rel="%s"' % rel
            if is_aff:
                attrs += ' data-affiliate="systeme"'
            return "<a %s>%s</a>" % (attrs, text)

        s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])", r"<em>\1</em>", s)
        return re.sub(r"\x00(\d+)\x00", lambda m: codes[int(m.group(1))], s)

    def cta(self):
        c = self.cfg
        return (
            '<aside class="cta-box"><p class="cta-title">Compare the current plans yourself</p>'
            "<p>Plan limits and prices change. The provider’s own pricing page is the source of truth.</p>"
            '<a class="cta" rel="%s" href="%s" data-affiliate="systeme">Check current Systeme.io plans</a>'
            '<p class="muted">Sponsored link. We may earn a commission if you sign up or purchase. '
            '<a href="%s/affiliate-disclosure/">Affiliate disclosure</a></p></aside>'
            % (AFF_REL, html.escape(c["affiliate_url"], quote=True), c["base"])
        )

    def render(self, md):
        lines = md.strip("\n").split("\n")
        out, i = [], 0
        while i < len(lines):
            ln = lines[i]
            if not ln.strip():
                i += 1
                continue
            if ln.strip() == "{{cta}}":
                out.append(self.cta())
                i += 1
                continue
            m = re.match(r"^(#{2,3})\s+(.*)$", ln)
            if m:
                lvl, text = len(m.group(1)), m.group(2).strip()
                out.append('<h%d id="%s">%s</h%d>' % (lvl, slugify(text), self.inline(text), lvl))
                i += 1
                continue
            if ln.strip() == "---":
                out.append("<hr>")
                i += 1
                continue
            if ln.lstrip().startswith("|") and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
                head = [c.strip() for c in ln.strip().strip("|").split("|")]
                i += 2
                rows = []
                while i < len(lines) and lines[i].lstrip().startswith("|"):
                    rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                    i += 1
                t = '<div class="table-wrap"><table><thead><tr>%s</tr></thead><tbody>' % "".join(
                    '<th scope="col">%s</th>' % self.inline(h) for h in head)
                for r in rows:
                    t += "<tr>%s</tr>" % "".join("<td>%s</td>" % self.inline(c) for c in r)
                out.append(t + "</tbody></table></div>")
                continue
            if re.match(r"^\s*[-*]\s+", ln) or re.match(r"^\s*\d+\.\s+", ln):
                ordered = bool(re.match(r"^\s*\d+\.\s+", ln))
                pat = r"^\s*\d+\.\s+(.*)$" if ordered else r"^\s*[-*]\s+(.*)$"
                items = []
                while i < len(lines) and re.match(pat, lines[i]):
                    items.append(re.match(pat, lines[i]).group(1))
                    i += 1
                tag = "ol" if ordered else "ul"
                out.append("<%s>%s</%s>" % (tag, "".join("<li>%s</li>" % self.inline(x) for x in items), tag))
                continue
            if ln.startswith(">"):
                buf = []
                while i < len(lines) and lines[i].startswith(">"):
                    buf.append(lines[i].lstrip("> ").strip())
                    i += 1
                out.append("<blockquote><p>%s</p></blockquote>" % self.inline(" ".join(buf)))
                continue
            buf = []
            while i < len(lines) and lines[i].strip() and not re.match(
                    r"^(#{2,3}\s|\s*[-*]\s+|\s*\d+\.\s+|>|\||---$|\{\{cta\}\})", lines[i].strip()):
                buf.append(lines[i].strip())
                i += 1
            if not buf:  # safety: avoid infinite loop on unexpected line
                buf.append(lines[i].strip())
                i += 1
            out.append("<p>%s</p>" % self.inline(" ".join(buf)))
        return "\n".join(out)


# ---------------------------------------------------------------- content
def parse_front_matter(text, name):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if not m:
        raise ValueError("%s: missing front matter" % name)
    meta = {}
    for line in m.group(1).split("\n"):
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, m.group(2)


def load_posts():
    posts = []
    for p in sorted((ROOT / "content" / "posts").glob("*.md")):
        meta, body = parse_front_matter(p.read_text("utf-8"), p.name)
        for key in ("title", "description", "date"):
            if not meta.get(key):
                raise ValueError("%s: missing %s" % (p.name, key))
        posts.append({
            "slug": p.stem, "title": meta["title"], "description": meta["description"],
            "date": dt.date.fromisoformat(meta["date"]),
            "updated": dt.date.fromisoformat(meta["updated"]) if meta.get("updated") else None,
            "body": body, "words": len(re.findall(r"\w+", body)),
        })
    posts.sort(key=lambda x: x["date"], reverse=True)
    return posts


def load_pages():
    pages = {}
    for p in sorted((ROOT / "content" / "pages").glob("*.md")):
        meta, body = parse_front_matter(p.read_text("utf-8"), p.name)
        pages[p.stem] = {"slug": p.stem, "title": meta["title"], "description": meta["description"], "body": body}
    return pages


# ---------------------------------------------------------------- templates
class Site:
    def __init__(self, cfg, day, hidden=()):
        self.cfg, self.day, self.r = cfg, day, Renderer(cfg, hidden)
        self.base = cfg["base"]

    def u(self, path):
        return self.base + path

    def layout(self, *, title, desc, path, body, og_type="website", ld=None, noindex=False, home=False):
        c = self.cfg
        full_title = c["site_name"] + " | " + c["tagline"] if home else "%s | %s" % (title, c["site_name"])
        canon = c["site_url"] + path
        nav = [("Guides", "/guides/"), ("Calculator", "/tools/stack-cost-calculator/"),
               ("About", "/about/"), ("Disclosure", "/affiliate-disclosure/")]
        navhtml = "".join('<a href="%s">%s</a>' % (self.u(p), t) for t, p in nav)
        ldhtml = "".join('<script type="application/ld+json">%s</script>' % json.dumps(x, ensure_ascii=False) for x in (ld or []))
        robots = '<meta name="robots" content="noindex">' if noindex else ""
        e = lambda s: html.escape(s, quote=True)
        return f"""<!doctype html>
<html lang="{c['language'][:2]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(full_title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{e(canon)}">
{robots}
<meta property="og:site_name" content="{e(c['site_name'])}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{e(title if not home else full_title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{e(canon)}">
<meta name="twitter:card" content="summary">
<meta name="theme-color" content="#205e47">
<link rel="icon" href="{self.u('/assets/favicon.svg')}" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="{e(c['site_name'])} guides" href="{self.u('/feed.xml')}">
<link rel="stylesheet" href="{self.u('/assets/style.css')}">
{ldhtml}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<div class="disclosure" role="note"><strong>Affiliate disclosure:</strong> We may earn a commission if you sign up or purchase through our partner links. <a href="{self.u('/affiliate-disclosure/')}">How we handle this</a>.</div>
<header class="site-header"><div class="wrap bar"><a class="brand" href="{self.u('/')}">{e(c['site_name'])}</a><nav aria-label="Main">{navhtml}</nav></div></header>
<main id="main">
{body}
</main>
<footer class="site-footer"><div class="wrap">
<p><strong>{e(c['site_name'])}</strong> is an independent educational resource. It is not affiliated with any provider except through referral links.</p>
<p><a href="{self.u('/guides/')}">Guides</a> · <a href="{self.u('/tools/stack-cost-calculator/')}">Calculator</a> · <a href="{self.u('/about/')}">About</a> · <a href="{self.u('/affiliate-disclosure/')}">Affiliate disclosure</a> · <a href="{self.u('/privacy/')}">Privacy</a> · <a href="{self.u('/feed.xml')}">RSS</a></p>
<p class="muted">© {self.day.year} {e(c['site_name'])}</p>
</div></footer>
</body>
</html>
"""

    # ---- pieces
    def card(self, p):
        return ('<article class="card"><h3><a href="%s">%s</a></h3><p>%s</p><p class="muted">%s · %d min read</p></article>'
                % (self.u("/guides/%s/" % p["slug"]), html.escape(p["title"]), html.escape(p["description"]),
                   p["date"].strftime("%b %d, %Y").replace(" 0", " "), max(1, round(p["words"] / 200))))

    def home(self, posts):
        c = self.cfg
        cards = "".join(self.card(p) for p in posts[:6])
        body = f"""<div class="wrap">
<section class="hero">
<p class="eyebrow">Independent business software guide</p>
<h1>Less admin. A simpler sales workflow.</h1>
<p class="lead">Learn how to connect your landing page, email follow-ups and digital offers without juggling unnecessary tools.</p>
<p class="muted">Affiliate disclosure: We may earn a commission if you sign up or purchase through our partner links.</p>
<p class="actions"><a class="cta" rel="{AFF_REL}" href="{html.escape(c['affiliate_url'], quote=True)}" data-affiliate="systeme">Explore Systeme.io</a>
<a class="cta alt" href="{self.u('/tools/stack-cost-calculator/')}">Estimate your stack cost</a></p>
</section>
<section class="panel trust"><h2>How this site works</h2>
<ul class="three">
<li><strong>Disclosed.</strong> Partner links are marked and explained on every page.</li>
<li><strong>Verified, not invented.</strong> We cite the provider’s own pages for plan facts and date them. We publish no reviews, testimonials or earnings claims.</li>
<li><strong>Private.</strong> No analytics, no cookies, no forms. Calculator values stay in your browser.</li>
</ul></section>
<section><h2>Latest guides</h2><div class="grid">{cards}</div>
<p><a href="{self.u('/guides/')}">All guides</a></p></section>
<section class="panel"><h2>What does your software stack cost?</h2>
<p>Enter your current monthly costs to estimate your annual spending, then compare it with the current price and features of any alternative before switching.</p>
<p><a class="cta" href="{self.u('/tools/stack-cost-calculator/')}">Open the calculator</a></p></section>
<section class="panel"><h2>Build your first automated sales workflow</h2>
<ol class="steps"><li>Choose one offer and describe who it helps.</li><li>Create a landing page with one clear action.</li><li>Collect email addresses with informed consent.</li><li>Send a welcome email and useful follow-up messages, with an unsubscribe option.</li><li>Test the entire purchase and delivery journey before promoting it.</li></ol>
<p>{self.r.inline("Each step has a guide: [the full workflow](/guides/simple-sales-workflow-for-independent-businesses/), [landing page checklist](/guides/landing-page-checklist/) and [email consent basics](/guides/email-consent-and-unsubscribe-basics/).")}</p></section>
<section class="panel"><h2>Is an all-in-one platform right for you?</h2>
<p>Systeme.io is one option to investigate for funnels, email marketing and digital offers. Check its current plan limits, export options and integrations. A specialist tool may be better if you need advanced scheduling, accounting or industry-specific features.</p>
<p><a href="{self.u('/guides/all-in-one-platform-or-separate-tools/')}">Read the decision guide</a> or <a rel="{AFF_REL}" href="{html.escape(c['affiliate_url'], quote=True)}" data-affiliate="systeme">visit the provider to compare current plans</a>.</p></section>
</div>"""
        ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": c["site_name"], "url": c["site_url"] + "/",
               "description": c["tagline"]}]
        return self.layout(title=c["site_name"], desc="Plan a simple sales and email workflow for your independent business. Plain-language guides, a stack cost calculator and clear affiliate disclosures.",
                           path="/", body=body, ld=ld, home=True)

    def guides_index(self, posts):
        cards = "".join(self.card(p) for p in posts)
        body = f'<div class="wrap"><h1>Guides</h1><p class="lead">Practical, plain-language guides for solo sellers and small teams. New guides publish on a schedule.</p><div class="grid">{cards}</div></div>'
        return self.layout(title="Guides", desc="Plain-language guides on sales funnels, email follow-up, landing pages and choosing business software.",
                           path="/guides/", body=body)

    def post(self, p, posts):
        c = self.cfg
        content = self.r.render(p["body"])
        others = [x for x in posts if x["slug"] != p["slug"]][:3]
        rel = "".join(self.card(x) for x in others)
        upd = ""
        if p["updated"]:
            upd = " · Updated %s" % p["updated"].strftime("%b %d, %Y").replace(" 0", " ")
        path = "/guides/%s/" % p["slug"]
        body = f"""<div class="wrap narrow"><article>
<p class="crumbs"><a href="{self.u('/')}">Home</a> / <a href="{self.u('/guides/')}">Guides</a></p>
<h1>{html.escape(p['title'])}</h1>
<p class="muted">{p['date'].strftime('%B %d, %Y').replace(' 0', ' ')}{upd} · {max(1, round(p['words'] / 200))} min read · By {html.escape(c['editor'])}</p>
<div class="prose">
{content}
</div>
<aside class="note"><strong>How we write.</strong> Guides are drafted with AI assistance and checked against provider pages that we cite. We have not hands-on tested any product unless a guide says so. This is general information, not legal, tax or financial advice. <a href="{self.u('/about/')}">About our process</a>.</aside>
{self.r.cta()}
</article>
<section><h2>More guides</h2><div class="grid">{rel}</div></section></div>"""
        ld = [
            {"@context": "https://schema.org", "@type": "Article", "headline": p["title"], "description": p["description"],
             "datePublished": p["date"].isoformat(), "dateModified": (p["updated"] or p["date"]).isoformat(),
             "author": {"@type": "Organization", "name": c["editor"]},
             "publisher": {"@type": "Organization", "name": c["site_name"]},
             "mainEntityOfPage": c["site_url"] + path},
            {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Home", "item": c["site_url"] + "/"},
                {"@type": "ListItem", "position": 2, "name": "Guides", "item": c["site_url"] + "/guides/"},
                {"@type": "ListItem", "position": 3, "name": p["title"], "item": c["site_url"] + path}]},
        ]
        return self.layout(title=p["title"], desc=p["description"], path=path, body=body, og_type="article", ld=ld)

    def tool(self):
        def field(name, label, hint="", value="0"):
            return (f'<div class="field"><label for="{name}">{label}</label>'
                    f'<input id="{name}" name="{name}" type="number" inputmode="decimal" min="0" step="0.01" value="{value}">'
                    + ('<span class="hint">%s</span>' % hint if hint else '') + '</div>')
        body = f"""<div class="wrap narrow">
<h1>What does your software stack cost?</h1>
<p class="lead">Enter your current monthly costs to estimate your annual spending. To test a switch, add the alternative’s monthly price from its current pricing page and your migration time. We do not fill in any provider prices for you.</p>
<form id="calc" class="panel" novalidate aria-describedby="verdict">
<h2>Your current monthly costs</h2>
<div class="fields">
{field('email', 'Email marketing ($/month)')}
{field('pages', 'Landing pages and funnels ($/month)')}
{field('courses', 'Course or membership tools ($/month)')}
{field('checkout', 'Checkout or storefront tools ($/month)')}
{field('other', 'Other connected tools ($/month)', 'Automation, scheduling, forms')}
</div>
<h2>Optional: compare a switch</h2>
<div class="fields">
{field('altMonthly', 'Alternative plan ($/month)', 'Copy it from the provider’s pricing page')}
{field('hours', 'Hours to migrate', 'Pages, emails, contacts, testing')}
{field('hourly', 'Value of one hour ($)')}
</div>
<h2>Result</h2>
<dl class="results">
<div><dt>Current monthly spending</dt><dd id="monthly">$0.00</dd></div>
<div><dt>Annual spending</dt><dd><output id="total" aria-live="polite">$0.00</output></dd></div>
<div><dt>One-time migration cost</dt><dd id="migration">$0.00</dd></div>
</dl>
<p id="verdict" aria-live="polite" class="verdict"></p>
<p class="muted">Calculator values stay in your browser and are never sent anywhere. The result covers subscription prices and your time only. Check transaction fees, limits and export options before switching.</p>
</form>
<noscript><p class="note">The calculator needs JavaScript. Annual spending is simply your monthly total multiplied by 12.</p></noscript>
{self.r.cta()}
</div>
<script src="{self.u('/assets/calc.js')}" defer></script>"""
        ld = [{"@context": "https://schema.org", "@type": "WebApplication", "name": "Software stack cost calculator",
               "url": self.cfg["site_url"] + "/tools/stack-cost-calculator/", "applicationCategory": "BusinessApplication",
               "operatingSystem": "Any", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}}]
        return self.layout(title="Software stack cost calculator", desc="Estimate your annual software spending and see how long a platform switch takes to pay back. Runs in your browser, nothing is stored.",
                           path="/tools/stack-cost-calculator/", body=body, ld=ld)

    def page(self, pg):
        body = '<div class="wrap narrow"><h1>%s</h1><div class="prose">%s</div></div>' % (html.escape(pg["title"]), self.r.render(pg["body"]))
        return self.layout(title=pg["title"], desc=pg["description"], path="/%s/" % pg["slug"], body=body)

    def not_found(self):
        body = f'<div class="wrap narrow"><h1>Page not found</h1><p>That page does not exist. Try the <a href="{self.u("/guides/")}">guides</a> or the <a href="{self.u("/")}">home page</a>.</p></div>'
        return self.layout(title="Page not found", desc="This page does not exist.", path="/404.html", body=body, noindex=True)


# ---------------------------------------------------------------- build
def write(out, rel, text):
    f = out / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, "utf-8")


def build(out_dir=None, day=None, quiet=False):
    cfg = load_config()
    day = day or today()
    out = Path(out_dir or os.environ.get("OUT_DIR") or ROOT / "public")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    shutil.copytree(ROOT / "assets", out / "assets")
    (out / ".nojekyll").write_text("")

    allposts = load_posts()
    posts = [p for p in allposts if p["date"] <= day]
    scheduled = [p for p in allposts if p["date"] > day]
    site = Site(cfg, day, hidden={p["slug"] for p in scheduled})
    pages = load_pages()

    urls = [("/", day)]
    write(out, "index.html", site.home(posts))
    write(out, "guides/index.html", site.guides_index(posts))
    urls.append(("/guides/", posts[0]["date"] if posts else day))
    for p in posts:
        write(out, "guides/%s/index.html" % p["slug"], site.post(p, posts))
        urls.append(("/guides/%s/" % p["slug"], p["updated"] or p["date"]))
    write(out, "tools/stack-cost-calculator/index.html", site.tool())
    urls.append(("/tools/stack-cost-calculator/", day))
    for slug, pg in pages.items():
        write(out, "%s/index.html" % slug, site.page(pg))
        urls.append(("/%s/" % slug, day))
    write(out, "404.html", site.not_found())

    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, d in urls:
        sm.append("<url><loc>%s</loc><lastmod>%s</lastmod></url>" % (html.escape(cfg["site_url"] + path), d.isoformat()))
    sm.append("</urlset>")
    write(out, "sitemap.xml", "\n".join(sm) + "\n")
    write(out, "robots.txt", "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % cfg["site_url"])

    items = []
    for p in posts[:20]:
        link = "%s/guides/%s/" % (cfg["site_url"], p["slug"])
        pub = format_datetime(dt.datetime.combine(p["date"], dt.time(12, 0), tzinfo=dt.timezone.utc))
        items.append("<item><title>%s</title><link>%s</link><guid>%s</guid><pubDate>%s</pubDate><description>%s</description></item>"
                     % (html.escape(p["title"]), link, link, pub, html.escape(p["description"])))
    write(out, "feed.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>%s</title><link>%s/</link><description>%s</description><language>%s</language>%s</channel></rss>\n'
          % (html.escape(cfg["site_name"]), cfg["site_url"], html.escape(cfg["tagline"]), cfg["language"], "".join(items)))

    # queue status for the owner
    msg = "Published %d guides; %d scheduled." % (len(posts), len(scheduled))
    warn = ""
    if scheduled:
        last = max(p["date"] for p in scheduled)
        msg += " Queue runs until %s (%d days)." % (last.isoformat(), (last - day).days)
        if (last - day).days < 14:
            warn = "Queue is under 14 days. Add new files to content/posts/."
    else:
        warn = "No scheduled guides. Add new files to content/posts/."
    if not quiet:
        print(msg)
        if warn:
            print("WARNING:", warn)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as fh:
            fh.write("### Publishing queue\n%s\n%s\n" % (msg, ("**" + warn + "**") if warn else ""))
    return {"out": out, "posts": posts, "scheduled": scheduled, "cfg": cfg, "warning": warn}


if __name__ == "__main__":
    build()
    sys.exit(0)
