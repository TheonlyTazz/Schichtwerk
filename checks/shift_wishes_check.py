"""Browser plus local Python HTTP solver, fictional staff only."""
import json
import os
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright
from coverage_navigation_check import KEY, PUBLIC, URL_PATH, fixture
from replan_diagnostics_check import PlannerPreview


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 820})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        read = lambda: json.loads(page.evaluate("(key) => localStorage.getItem(key)", KEY))
        seed = fixture(read())
        seed["employees"][0]["weeklyTargetMinutes"] = None
        peer = dict(seed["employees"][0], id="e2", name="Demo 2")
        seed["employees"].append(peer)
        seed["rules"][0].update(min=1, max=1, dates=["2027-01-19", "2027-01-20"])
        seed["assignments"] = [
            dict(id="fixed1", employeeId="e1", shiftId="am", date="2027-01-19", locked=True),
            dict(id="draft1", employeeId="e1", shiftId="am", date="2027-01-20", locked=False),
        ]
        seed["actualWork"] = [dict(date="2027-01-02", employeeId="e1", minutes=0)]
        seed["wishes"] = [dict(employeeId="e1", date="2027-02-01", kind="free", shiftId=None)]
        page.evaluate("([key,data]) => localStorage.setItem(key,JSON.stringify(data))", [KEY, seed])
        page.reload()
        section = page.locator("details.shift-wishes")
        summary = section.locator(":scope > summary")
        summary.click()

        def save(person, date, kind, shift=None):
            section.get_by_label("Person", exact=True).select_option(person)
            section.get_by_label("Datum", exact=True).select_option(date)
            section.get_by_label("Wunschart").select_option(kind)
            if shift is not None:
                section.get_by_label("Gewünschte Schicht").select_option(shift)
            section.get_by_role("button", name="Wunsch speichern", exact=True).click()

        save("e1", "2027-01-19", "free")
        save("e1", "2027-01-20", "free")
        save("e2", "2027-01-20", "work", "am")
        expect(summary).to_contain_text("0 von 3")
        before = read()
        save("e1", "2027-01-20", "work", "am")
        expect(page.get_by_role("alert")).to_contain_text("bereits einen Wunsch")
        assert read() == before
        # The edit form cannot accidentally move the wish to another person or day.
        row = section.locator(".wish-row").filter(has_text="20.01.2027 · Demo 2")
        row.get_by_role("button", name="Bearbeiten").click()
        expect(section.get_by_label("Person", exact=True)).to_be_disabled()
        expect(section.get_by_label("Datum", exact=True)).to_be_disabled()
        expect(section.get_by_label("Gewünschte Schicht")).to_have_value("am")
        section.get_by_role("button", name="Änderung speichern").click()
        expect(summary).to_be_focused()

        with page.expect_request("**/api/matrix/optimize") as request:
            page.get_by_role("button", name="Optimieren", exact=True).click()
        payload = request.value.post_data_json
        assert payload["schemaVersion"] == 12 and "actualWork" not in payload
        assert len(payload["wishes"]) == 3 and all(w["date"].startswith("2027-01") for w in payload["wishes"])
        expect(summary).to_contain_text("2 von 3", timeout=25000)
        expect(section.locator(".wish-row").filter(has_text="19.01.2027")).to_contain_text("Nicht erfüllt")
        expect(row).to_contain_text("Wunschdienst · AM")
        if width == 1024 and (image := os.getenv("SCHICHT_WISH_SCREENSHOT")):
            section.screenshot(path=image)
        after = read()
        assert after["actualWork"] == before["actualWork"] and after["wishes"] == before["wishes"]
        assert any(a == seed["assignments"][0] for a in after["assignments"])
        assert [(a["employeeId"], a["date"]) for a in after["assignments"] if a["date"] == "2027-01-20"] == [("e2", "2027-01-20")]
        page.reload()
        expect(summary).to_contain_text("2 von 3")
        summary.click()
        row.get_by_role("button", name="Entfernen").click()
        expect(summary).to_contain_text("1 von 2")
        assert len(read()["wishes"]) == 3 and read()["assignments"] == after["assignments"]
        assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        assert not errors, errors
    finally:
        page.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(PlannerPreview, directory=PUBLIC)) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
                for width in (390, 1024):
                    check(browser, f"http://127.0.0.1:{server.server_port}{URL_PATH}", width)
                    print(f"Verified soft wishes, lock precedence, review and persistence at {width}px.")
        finally:
            server.shutdown()
            worker.join()
