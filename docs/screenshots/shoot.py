"""Screenshots of the console for the README: `cd web && npm run build && npm run preview`, then run this."""

import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4345/"
OUT = sys.argv[2] if len(sys.argv) > 2 else "docs/screenshots"

with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    page = b.new_page(viewport={"width": 1360, "height": 1100}, device_scale_factor=1)
    page.goto(URL)
    page.wait_for_selector("text=A prepared claim", timeout=60000)
    page.wait_for_timeout(1200)
    page.screenshot(path=f"{OUT}/top.png", full_page=False)
    page.locator(".queue button").filter(has_text="pre-existing").first.click()
    page.wait_for_timeout(800)
    page.locator("#desk").scroll_into_view_if_needed()
    page.evaluate("window.scrollTo(0, document.querySelector('#desk').getBoundingClientRect().top + window.scrollY - 24)")
    page.wait_for_timeout(500)
    page.screenshot(path=f"{OUT}/claim.png", full_page=False)
    page.screenshot(path=f"{OUT}/full.png", full_page=True)
    b.close()
