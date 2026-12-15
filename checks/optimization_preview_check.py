"""Real production Vue and Python solver; no real roster is used."""
import json
import os
import subprocess
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright
from coverage_navigation_check import KEY, PUBLIC, URL_PATH, fixture
from replan_diagnostics_check import PlannerPreview


def check(browser, url, width):
    context = browser.new_context(viewport={"width": width, "height": 820}, accept_downloads=True)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        read = lambda: json.loads(page.evaluate("(key) => localStorage.getItem(key)", KEY))
        seed = fixture(read())
        seed["employees"][0]["weeklyTargetMinutes"] = None
        seed["employees"].append(dict(seed["employees"][0], id="e2", name="Demo 2"))
        seed["rules"][0].update(min=1, max=1, dates=["2027-01-19", "2027-01-20"])
        seed["assignments"] = [
            dict(id="fixed1", employeeId="e1", shiftId="am", date="2027-01-19", locked=True),
            dict(id="draft1", employeeId="e1", shiftId="am", date="2027-01-20", locked=False),
            dict(id="previous", employeeId="e2", shiftId="am", date="2026-12-31", locked=True),
        ]
        seed["actualWork"] = [dict(date="2027-01-02", employeeId="e1", minutes=0)]
        seed["wishes"] = [dict(employeeId="e2", date="2027-01-20", kind="work", shiftId="am")]
        page.evaluate("([key,data]) => localStorage.setItem(key,JSON.stringify(data))", [KEY, seed])
        page.reload()
        section = page.get_by_role("region", name="Vorschlag vor Übernahme")
        preview = page.get_by_role("button", name="Vorschau berechnen", exact=True)
        scope = page.get_by_label("Planungszeitraum")
        apply = section.get_by_role("button", name="Vorschlag übernehmen", exact=True)
        discard = section.get_by_role("button", name="Vorschlag verwerfen", exact=True)

        def calculate():
            preview.click()
            expect(section.get_by_role("heading", level=2)).to_be_focused(timeout=25000)

        def pdf_text():
            with page.expect_download() as downloaded:
                page.get_by_role("button", name="PDF exportieren", exact=True).click()
            return subprocess.check_output(["pdftotext","-layout",str(downloaded.value.path()),"-"],text=True)

        before = read()
        scope.select_option("2027-01-20")
        baseline_pdf = pdf_text()
        calculate()
        expect(section).to_contain_text("Ab 20.01.2027")
        expect(section).to_contain_text("1 hinzu · 1 weg · 0:00 Std. Planzeit netto")
        section.locator("summary").click()
        expect(section).to_contain_text("Weg · Demo 1 · AM")
        expect(section).to_contain_text("Hinzu · Demo 2 · AM")
        expect(section.locator("time")).to_have_attribute("datetime", "2027-01-20")
        assert read() == before and pdf_text() == baseline_pdf
        if width == 1024 and (image := os.getenv("SCHICHT_PREVIEW_SCREENSHOT")):
            section.screenshot(path=image)
        scope.select_option("2027-01-21")
        expect(apply).to_be_disabled()
        expect(section.get_by_role("status")).to_contain_text("Bitte neu berechnen")
        discard.click()
        expect(preview).to_be_focused()
        assert read() == before

        scope.select_option("2027-01-20")
        calculate()
        other = context.new_page()
        other.goto(url)
        other.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        other.evaluate("(key) => {const plan=JSON.parse(localStorage.getItem(key));"
                       "plan.actualWork[0].minutes=30;localStorage.setItem(key,JSON.stringify(plan));}", KEY)
        other.close()
        apply.click()
        expect(page.get_by_role("alert")).to_contain_text("anderen Tab")
        expect(section).to_have_count(0)
        assert read()["actualWork"][0]["minutes"] == 30
        assert read()["assignments"] == before["assignments"]

        page.reload()
        scope.select_option("2027-01-20")
        calculate()
        apply.click()
        expect(section).to_have_count(0)
        expect(page.get_by_text("Vorschlag übernommen.", exact=True)).to_be_visible()
        saved = read()
        assert saved["wishes"] == before["wishes"] and saved["actualWork"][0]["minutes"] == 30
        assert all(any(a == original for a in saved["assignments"]) for original in seed["assignments"] if original["locked"])
        assert [(a["employeeId"], a["date"]) for a in saved["assignments"] if a["date"] == "2027-01-20"] == [("e2", "2027-01-20")]
        assert pdf_text() != baseline_pdf
        calculate()
        expect(section).to_contain_text("Keine Änderungen an den Einsätzen")
        expect(apply).to_have_count(0)
        assert read() == saved
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        assert not errors, errors
    finally:
        context.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(PlannerPreview, directory=PUBLIC)) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
                for width in (390, 1024):
                    check(browser, f"http://127.0.0.1:{server.server_port}{URL_PATH}", width)
                    print(f"Verified read-only replan preview, cutoff, stale writes and commit at {width}px.")
        finally:
            server.shutdown()
            worker.join()
