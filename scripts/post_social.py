#!/usr/bin/env python3
"""Optional, free organic distribution: announce guides published today on Bluesky and/or Mastodon.

Runs from the scheduled GitHub Action. Does nothing unless credentials are set as repository secrets:
  BLUESKY_HANDLE, BLUESKY_APP_PASSWORD         (create an app password in Bluesky settings; never your main password)
  MASTODON_URL (e.g. https://mastodon.social), MASTODON_TOKEN

Only guides dated today (UTC) are announced, so reruns on other days do nothing.
The posts link to the guide on your site, never directly to an affiliate link.
Use --dry-run to print what would be sent. The network calls are not exercised by the test suite.
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import build  # noqa: E402


def guide_url(cfg, post):
    return "%s/guides/%s/" % (cfg["site_url"], post["slug"])


def short_text(post, limit=280):
    text = "%s\n\n%s" % (post["title"], post["description"])
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def bluesky_record(post, url, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    return {
        "$type": "app.bsky.feed.post",
        "text": short_text(post),
        "createdAt": now.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        "langs": ["en"],
        "embed": {"$type": "app.bsky.embed.external",
                  "external": {"uri": url, "title": post["title"], "description": post["description"]}},
    }


def mastodon_form(post, url):
    return {"status": "%s\n\n%s" % (short_text(post, 440), url), "visibility": "public", "language": "en"}


def _request(url, data, headers):
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8") or "{}")


def send_bluesky(post, url):
    handle, pw = os.environ.get("BLUESKY_HANDLE"), os.environ.get("BLUESKY_APP_PASSWORD")
    if not (handle and pw):
        return False
    sess = _request("https://bsky.social/xrpc/com.atproto.server.createSession",
                    json.dumps({"identifier": handle, "password": pw}).encode(), {"Content-Type": "application/json"})
    body = {"repo": sess["did"], "collection": "app.bsky.feed.post", "record": bluesky_record(post, url)}
    _request("https://bsky.social/xrpc/com.atproto.repo.createRecord", json.dumps(body).encode(),
             {"Content-Type": "application/json", "Authorization": "Bearer " + sess["accessJwt"]})
    return True


def send_mastodon(post, url, day):
    base, token = os.environ.get("MASTODON_URL"), os.environ.get("MASTODON_TOKEN")
    if not (base and token):
        return False
    from urllib.parse import urlencode
    _request(base.rstrip("/") + "/api/v1/statuses", urlencode(mastodon_form(post, url)).encode(),
             {"Authorization": "Bearer " + token, "Idempotency-Key": "%s-%s" % (post["slug"], day.isoformat()),
              "Content-Type": "application/x-www-form-urlencoded"})
    return True


def main(argv):
    dry = "--dry-run" in argv
    cfg, day = build.load_config(), build.today()
    due = [p for p in build.load_posts() if p["date"] == day]
    if not due:
        print("No guide is dated %s; nothing to announce." % day)
        return 0
    for p in due:
        url = guide_url(cfg, p)
        if dry:
            print(json.dumps({"bluesky": bluesky_record(p, url), "mastodon": mastodon_form(p, url)}, indent=2))
            continue
        for name, fn in (("Bluesky", lambda: send_bluesky(p, url)), ("Mastodon", lambda: send_mastodon(p, url, day))):
            try:
                print("%s: %s" % (name, "posted" if fn() else "skipped (no credentials)"))
            except Exception as exc:  # never fail the site deploy because a social post failed
                print("%s: failed (%s)" % (name, exc))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
