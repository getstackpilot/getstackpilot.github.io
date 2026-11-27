"""Optional real-browser check (needs Playwright + Chrome). Run:  python tests/browser_check.py [chrome-path]
Serves ./public on localhost, drives the calculator, checks console errors and mobile overflow, saves screenshots to tests/shots/."""
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "tests" / "shots"
SHOTS.mkdir(exist_ok=True)


def serve():
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(ROOT / "public"))
    handler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8000), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    chrome = sys.argv[1] if len(sys.argv) > 1 else "/usr/bin/google-chrome"
    srv = serve()
    failures, errors = [], []
    base = "http://127.0.0.1:8000"
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"])
        for name, vp in (("desktop", {"width": 1280, "height": 900}), ("mobile", {"width": 375, "height": 800})):
            page = browser.new_page(viewport=vp)
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            for path in ("/", "/guides/", "/guides/systeme-io-what-to-check-before-you-sign-up/", "/tools/stack-cost-calculator/", "/about/"):
                resp = page.goto(base + path)
                if resp.status != 200:
                    failures.append("%s %s -> %s" % (name, path, resp.status))
                over = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
                if over:
                    failures.append("%s %s has horizontal overflow" % (name, path))
            page.goto(base + "/tools/stack-cost-calculator/")
            page.fill("#email", "40")
            page.fill("#pages", "20.5")
            if page.inner_text("#total").strip() != "$726.00":
                failures.append("%s annual total wrong: %s" % (name, page.inner_text("#total")))
            page.fill("#altMonthly", "30")
            page.fill("#hours", "10")
            page.fill("#hourly", "20")
            if "$200.00" not in page.inner_text("#migration"):
                failures.append("%s migration cost wrong" % name)
            if "recovered in about" not in page.inner_text("#verdict"):
                failures.append("%s verdict missing: %r" % (name, page.inner_text("#verdict")))
            page.fill("#email", "-5")
            page.fill("#pages", "")
            if page.inner_text("#total").strip() != "$0.00":
                failures.append("%s invalid input not zeroed" % name)
            page.fill("#email", "40")
            page.fill("#pages", "20.5")
            page.screenshot(path=str(SHOTS / ("calculator-%s.png" % name)), full_page=True)
            page.goto(base + "/")
            page.screenshot(path=str(SHOTS / ("home-%s.png" % name)), full_page=True)
            hrefs = page.eval_on_selector_all("a[data-affiliate]", "els => els.map(e => e.href)")
            if not hrefs or any(h != "https://systeme.io/?sa=sa02874007874e62bf189e3978792678ed4bc15119" for h in hrefs):
                failures.append("%s affiliate href mismatch: %s" % (name, hrefs))
            page.close()
        browser.close()
    srv.shutdown()
    if errors:
        failures.append("console errors: %s" % errors)
    print("FAILURES:\n" + "\n".join(failures) if failures else "browser checks passed (desktop + mobile)")
    sys.exit(1 if failures else 0)


main()
