"""Verify export-review links and the existing PDF using fictional staff.

Build the Vue app before running. Requires Playwright Chromium and pdftotext.
No Laravel backend or external PDF service is used.
"""
import json
import os
import subprocess
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright

from coverage_navigation_check import KEY, PUBLIC, URL_PATH, Preview, fixture


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 820}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        current = lambda: page.evaluate("(key) => localStorage.getItem(key)", KEY)

        def load(state):
            page.evaluate("([key,data]) => localStorage.setItem(key,JSON.stringify(data))", [KEY, state])
            page.reload()

        seed = fixture(json.loads(current()))
        seed["employees"][0]["absences"] = [dict(date="2027-01-21", kind="vacation", creditMinutes=None)]
        seed["rules"].append(dict(seed["rules"][0], id="demo-extra", name="Weitere Mindestregel", min=1))
        load(seed)
        initial = current()
        review = page.locator("details.print-checks")
        review.locator("summary").focus()
        review.locator("summary").press("Enter")
        expect(review).to_contain_text("3 Tage mit Besetzungslücken")
        expect(review).to_contain_text("1 offene Gutschrift")
        if width == 1024 and (image := os.getenv("SCHICHT_PRINT_REVIEW_SCREENSHOT")):
            review.screenshot(path=image)
        for label, section, dest in [
            ("Tagesbesetzung prüfen", "coverage", "summary"),
            ("Konflikte und Hinweise prüfen", "issues", "h2"),
            ("Urlaubsgutschriften prüfen", "vacation", "summary"),
            ("Stunden aufschlüsseln", "hours", "summary"),
        ]:
            button = review.get_by_role("button", name=label)
            button.focus()
            button.press("Enter")
            paragraph = page.locator(f"#print-check-{section} {dest}").first
            expect(paragraph).to_be_focused()
            expect(paragraph).to_be_in_viewport()
            if dest == "summary":
                expect(page.locator(f"details#print-check-{section}[open]")).to_have_count(1)
            assert current() == initial, "Review must not edit the draft"
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        with page.expect_download() as downloaded:
            page.get_by_role("button", name="PDF exportieren", exact=True).click()
        text = subprocess.check_output(["pdftotext", "-layout", str(downloaded.value.path()), "-"], text=True)
        header = next(line for line in text.splitlines() if all(col in line for col in ("Soll", "Plan", "Dienstfrei")))
        assert header.index("Soll") < header.index("Plan") < header.index("Dienstfrei"), header
        assert current() == initial, "PDF export must not edit the draft"

        seed["rules"] = []
        seed["employees"][0]["absences"][0]["creditMinutes"] = 0
        load(seed)
        review.locator("summary").click()
        expect(review).to_contain_text("Keine täglichen Mindestregeln eingestellt")
        expect(review).to_contain_text("0 offene Gutschriften")
        assert not errors, errors
    finally:
        page.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Preview, directory=PUBLIC)) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
                for width in (390, 1024):
                    check(browser, f"http://127.0.0.1:{server.server_port}{URL_PATH}", width)
                    print(f"Verified read-only print review, keyboard navigation and original PDF at {width}px.")
        finally:
            server.shutdown()
            worker.join()
