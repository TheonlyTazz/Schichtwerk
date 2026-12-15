"""Browser regression for explicit sequential actual-time entry with fictional staff."""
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
        day.select_option("2027-01-12")
        initial = read()
        duration.fill("7:66")
        step.click()
        expect(panel.get_by_role("alert")).to_have_text("Bitte eine Dauer von 0:00 bis 24:00 eingeben, z. B. 7:30.")
        expect(day).to_have_value("2027-01-12")
        assert read() == initial

        duration.fill("7:30")
        if width == 1024 and (image := os.getenv("SCHICHT_SEQUENCE_SCREENSHOT")):
            panel.locator("form").screenshot(path=image)
        step.press("Enter")
        expect(day).to_have_value("2027-01-16")
        expect(duration).to_have_value("")
        expect(duration).to_be_focused()
        expect(panel.get_by_role("status")).to_have_text("Nächster offener geplanter Tag: 16.01.2027.")
        expect(step).to_have_count(0)  # No wrap to 03.01, coworker or next month.
        saved = read()
        assert saved == {**initial, "actualWork": initial["actualWork"] + [
            dict(date="2027-01-12", employeeId="e1", minutes=450),
        ]}

        duration.fill("0:00")
        duration.press("Enter")
        expect(day).to_have_value("2027-01-16")
        expect(duration).to_have_value("0:00")
        assert read()["actualWork"][-1] == dict(date="2027-01-16", employeeId="e1", minutes=0)

        # Existing drafts and the entered duration survive a failed stale-snapshot write.
        day.select_option("2027-01-03")
        # Reload a fixture with a second, still-open planned day to exercise the button.
        write({**read(), "actualWork": saved["actualWork"]})
        page.reload()
        panel.locator(":scope > summary").click()
        day.select_option("2027-01-03")
        duration.fill("2:00")
        newer = read()
        newer["actualWork"].append(dict(date="2027-01-14", employeeId="e2", minutes=30))
        write(newer)
        step.click()
        expect(day).to_have_value("2027-01-03")
        expect(duration).to_have_value("2:00")
        expect(panel.get_by_role("alert")).to_have_text("Nicht gespeichert. Der aktuelle Tag bleibt ausgewählt.")
        assert read() == newer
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
                    print(f"Verified successive actual-time entry, explicit zero, scope and failed saves at {width}px.")
        finally:
            server.shutdown()
            worker.join()
