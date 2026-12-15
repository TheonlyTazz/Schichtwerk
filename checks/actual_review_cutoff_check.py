"""Browser regression for an explicit cutoff for the missing actual-time review with fictional staff."""
import json
import os
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright
from coverage_navigation_check import KEY, PUBLIC, URL_PATH, Preview, fixture


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 900}, locale="de-DE")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)

        def read():
            return json.loads(page.evaluate("(key) => localStorage.getItem(key)", KEY))

        def write(state):
            page.evaluate("([key,data]) => localStorage.setItem(key,JSON.stringify(data))", [KEY, state])

        seed = fixture(read())
        seed["employees"].append(dict(seed["employees"][0], id="e2", name="Demo 2"))
        seed["assignments"] = [
            dict(id=f"k{i}", employeeId=employee, shiftId="am", date=date, locked=True)
            for i, (employee, date) in enumerate((
                ("e1", "2027-01-03"), ("e1", "2027-01-12"), ("e1", "2027-01-13"),
                ("e2", "2027-01-14"), ("e1", "2027-01-16"), ("e1", "2027-02-01"),
            ))
        ]
        seed["actualWork"] = [dict(date="2027-01-13", employeeId="e1", minutes=0)]
        write(seed)
        page.reload()
        panel = page.locator("details").filter(has=page.get_by_text("Ist-Arbeitszeit erfassen", exact=True))
        panel.locator(":scope > summary").click()
        day = panel.locator("#actual-date")
        duration = panel.locator("#actual-duration")
        step = panel.get_by_role("button", name="Speichern und weiter", exact=True)
        review = panel.locator("details.actual-review")
        review.locator("summary").click()
        cutoff = review.get_by_label("Offene Tage bis einschließlich")
        candidates = review.get_by_role("list", name="Geplante Tage ohne Ist-Eintrag")
        day.select_option("2027-01-03")
        duration.fill("7:30")
        initial = read()
        expect(candidates.get_by_role("button")).to_have_count(3)

        cutoff.fill("2027-02-01")
        expect(review.get_by_role("alert")).to_have_text("Bitte ein Datum im angezeigten Monat wählen.")
        expect(step).to_have_count(0)
        expect(day).to_have_value("2027-01-03")
        expect(duration).to_have_value("7:30")
        cutoff.fill("2027-01-01")
        expect(review.get_by_text("Bis einschließlich 01.01.2027 ist kein geplanter Tag ohne Ist-Eintrag offen.")).to_be_visible()
        expect(step).to_have_count(0)
        cutoff.fill("2027-01-12")
        expect(candidates.get_by_role("button")).to_have_count(2)
        expect(candidates.get_by_role("button", name="Ist-Zeit am 16.01.2027 erfassen")).to_have_count(0)
        assert initial == read()

        step.press("Enter")
        expect(day).to_have_value("2027-01-12")
        expect(duration).to_have_value("")
        expect(duration).to_be_focused()
        expect(step).to_have_count(0)  # 13th is explicit zero; 16th is past the cutoff.
        saved = {**initial, "actualWork": initial["actualWork"] + [
            dict(date="2027-01-03", employeeId="e1", minutes=450),
        ]}
        assert read() == saved

        if width == 1024 and (image := os.getenv("SCHICHT_CUTOFF_SCREENSHOT")):
            panel.screenshot(path=image)
        review.get_by_role("button", name="Alle offenen Tage anzeigen").press("Enter")
        expect(cutoff).to_have_value("")
        expect(cutoff).to_be_focused()
        expect(candidates.get_by_role("button")).to_have_count(2)
        expect(step).to_be_visible()
        assert read() == saved
        cutoff.fill("2027-01-12")
        page.locator("input[type=month]").fill("2027-02")
        expect(review.locator("summary")).to_have_text("1 geplanter Tag ohne Ist-Eintrag")
        if not review.evaluate("(el) => el.open"):
            review.locator("summary").click()
        expect(cutoff).to_have_value("")
        expect(candidates.get_by_role("button", name="Ist-Zeit am 01.02.2027 erfassen")).to_be_visible()
        assert read() == {**saved, "month": "2027-02"}
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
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
                    print(f"Verified actual-time review cutoff, scope, explicit zero and month reset at {width}px.")
        finally:
            server.shutdown()
            worker.join()
