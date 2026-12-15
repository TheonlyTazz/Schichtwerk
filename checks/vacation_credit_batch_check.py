"""Exercise explicitly selected vacation credits in the built planner using synthetic staff."""
import copy
import json
import os
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright
from coverage_navigation_check import KEY, PUBLIC, URL_PATH, Preview, fixture


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 820})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        read = lambda: json.loads(page.evaluate("(key) => localStorage.getItem(key)", KEY))
        seed = fixture(read())
        leave = lambda date, minutes=None: dict(date=date, kind="vacation", creditMinutes=minutes)
        seed["employees"][0]["absences"] = [leave(date) for date in (
            "2027-01-21", "2027-01-22", "2027-01-23", "2027-01-25", "2027-02-01")]
        seed["employees"][0]["absences"].append(leave("2027-01-24", 30))
        coworker = dict(seed["employees"][0], id="e2", name="Demo 2", absences=[leave("2027-01-21")])
        seed["employees"].append(coworker)
        seed["actualWork"] = [dict(date="2027-01-02", employeeId="e1", minutes=0)]
        page.evaluate("([key,data]) => localStorage.setItem(key,JSON.stringify(data))", [KEY, seed])
        page.reload()
        section = page.locator("#print-check-vacation")
        summary = section.locator(":scope > summary")
        summary.click()
        expect(summary).to_contain_text("5 offene Urlaubsgutschriften")
        batch = section.locator(".vacation-batch")
        batch.locator("summary").click()
        amount = batch.get_by_role("spinbutton")
        submit = batch.get_by_role("button", name="Auswahl bestätigen")
        expect(amount).to_have_value("")
        expect(submit).to_be_disabled()
        days = batch.get_by_role("checkbox")
        expect(days).to_have_count(4)
        before = read()
        amount.fill("0")
        expect(submit).to_be_disabled()
        batch.get_by_role("button", name="Alle offenen Tage auswählen").click()
        expect(days.and_(page.locator(":checked"))).to_have_count(4)
        batch.get_by_role("button", name="Auswahl aufheben").click()
        expect(days.and_(page.locator(":checked"))).to_have_count(0)
        batch.get_by_role("checkbox", name="21.01.2027").check()
        batch.get_by_role("checkbox", name="23.01.2027").check()
        expect(batch.get_by_text("2 ausgewählt · 0 Minuten gesamt")).to_be_visible()
        assert read() == before, "Selection, clear and typing must not save anything"
        submit.press("Enter")
        expect(summary).to_be_focused()
        expect(summary).to_contain_text("3 offene Urlaubsgutschriften")
        expected = copy.deepcopy(before)
        for entry in expected["employees"][0]["absences"]:
            if entry["date"] in ("2027-01-21", "2027-01-23"):
                entry["creditMinutes"] = 0
        assert read() == expected, "Only the selected vacation credits may change"
        expect(amount).to_have_value("")
        expect(days.and_(page.locator(":checked"))).to_have_count(0)
        batch.get_by_role("button", name="Alle offenen Tage auswählen").click()
        amount.fill("210")
        expect(batch.get_by_text("2 ausgewählt · 420 Minuten gesamt")).to_be_visible()
        if width == 1024 and (image := os.getenv("SCHICHT_BATCH_SCREENSHOT")):
            batch.screenshot(path=image)
        submit.click()
        expect(summary).to_contain_text("1 offene Urlaubsgutschrift")
        expect(batch).to_have_count(0)
        for entry in expected["employees"][0]["absences"]:
            if entry["date"] in ("2027-01-22", "2027-01-25"):
                entry["creditMinutes"] = 210
        assert read() == expected
        page.reload()
        expect(summary).to_contain_text("1 offene Urlaubsgutschrift")
        assert read() == expected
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
                    print(f"Verified atomic vacation-credit selection and persisted zero/nonzero credits at {width}px.")
        finally:
            server.shutdown()
            worker.join()
