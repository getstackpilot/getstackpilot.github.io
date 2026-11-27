# StackPilot

A static, free-to-host affiliate content site. Standard-library Python builds it; no paid services, no dependencies, no analytics.

## Launch in about 10 minutes (one time)

1. Create a free GitHub account and a new repository (public is simplest for free Pages).
2. Upload everything in this folder to it (or `git push`).
3. In the repository: **Settings > Pages > Build and deployment > Source: GitHub Actions**.
4. Open the **Actions** tab and run **Build, test and publish** once (or just push). Your site URL appears in the run summary.
5. Optional: if you use a custom domain, add a repository variable **SITE_URL** (Settings > Secrets and variables > Actions > Variables), for example `https://stackpilot.example`.
6. Optional but worthwhile: add the site to Google Search Console and submit `/sitemap.xml`. This needs your login, so it cannot be automated.

After that the site rebuilds every day at 12:17 UTC, runs the tests, and publishes any guide whose date has arrived.

## Publishing new guides (the scheduled queue)

Each guide is one file in `content/posts/`:

```
---
title: Your title (under about 55 characters)
description: One sentence, 50 to 160 characters.
date: 2027-01-12
---

Markdown body. Use {{cta}} on its own line to place the affiliate call-to-action box.
```

- A guide goes live on its `date` (UTC). Future dates stay hidden, and links to them show as plain text until they publish.
- 3 guides are live now and 5 are scheduled through 2026-12-15. **The queue runs out after that.** Every build prints, and the Actions summary shows, how many days are left and warns under 14 days.
- Link to the affiliate URL in Markdown with `[text](aff)`. The URL lives only in `config.json`.
- Rules that keep the site trustworthy: cite the provider's own pages for facts and date them, do not claim hands-on testing you have not done, no invented reviews, testimonials or earnings. The tests block several of these patterns.

## Affiliate link

`config.json` holds the Systeme.io URL exactly as supplied. Tests fail if it changes, if any affiliate link is missing `rel="sponsored"`, or if any page lacks the disclosure.

## Free organic marketing

- RSS feed at `/feed.xml` and a sitemap for search engines, both generated automatically.
- Each guide has title, description, canonical URL, Open Graph tags and Article / Breadcrumb structured data.
- Optional auto-announcements: add repository secrets `BLUESKY_HANDLE` + `BLUESKY_APP_PASSWORD` and/or `MASTODON_URL` + `MASTODON_TOKEN`. The daily run then announces any guide published that day, linking to the guide (never directly to the affiliate link). Without the secrets it does nothing. Use an app password, not your main password.
- Do not bid on the provider's brand name in paid search; the provider's affiliate terms restrict this, and this site uses no paid ads anyway. Read the full affiliate agreement in your Systeme.io account before promoting.

## Other free hosts

Cloudflare Pages or Netlify: build command `python build.py`, publish directory `public`. Scheduled publishing then needs a daily rebuild trigger (their free build hooks plus a free cron, or keep using the GitHub Action).

## Local use

```
python build.py                                   # writes ./public
python -m http.server -d public 8000              # preview at http://localhost:8000
python -m unittest discover -s tests -v           # 25 tests
python tests/browser_check.py                     # optional: needs Playwright and Chrome
BUILD_DATE=2026-12-16 python build.py             # preview a future date
```

## Things to fill in

- `config.json` > `contact_email`: not used yet. Add a contact route to the About page when you have one.
- The About page says guides are drafted with AI assistance. Keep that honest if your process changes.
