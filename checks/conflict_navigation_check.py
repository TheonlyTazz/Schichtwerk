"""Verify direct conflict-to-grid navigation in built Vue with fictional staff."""
import copy
import json
import os
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright

from coverage_navigation_check import KEY, PUBLIC, URL_PATH, Preview, fixture


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 780})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        saved = lambda: page.evaluate("(key) => localStorage.getItem(key)", KEY)
        seed = fixture(json.loads(saved()))
        person = seed["employees"][0]
        seed["employees"] = [dict(copy.deepcopy(person), id=f"e{i}", name=f"Demo {i}") for i in range(1, 10)]
        seed["employees"][-1]["absences"] = [dict(date="2027-01-29", kind="vacation", creditMinutes=None)]
        seed["shifts"].append(dict(seed["shifts"][0], id="desk", code="BÜ", planRow="Büro"))
        seed["assignments"].append(dict(id="fixed9", employeeId="e9", shiftId="am", date="2027-01-29", locked=True))
        seed["rules"] = [
            dict(seed["rules"][0], staffingGroup="demo-team", roleIds=[seed["roles"][0]["id"]], dates=["2027-01-18"]),
            dict(seed["rules"][0], id="daily", name="Tagesprüfung", dates=["2027-01-24"]),
            dict(seed["rules"][0], id="summary", name="Wochenprüfung", scope="week", dates=[]),
        ]
        page.evaluate("([key,data]) => localStorage.setItem(key,JSON.stringify(data))", [KEY, seed])
        page.reload()
        before = saved()

        issues = page.locator("#print-check-issues")
        person_jump = issues.get_by_role("button", name="Demo 9 am 29.01.2027 im Dienstplan anzeigen")
        expect(person_jump).to_have_count(1)
        person_jump.focus()
        person_jump.press("Enter")
        target = page.locator('tr[data-plan-employee="e9"] td[data-assignment-date="2027-01-29"]:focus')
        expect(target).to_contain_text("AM")
        expect(target).to_contain_text("Urlaub")
        expect(target).to_be_in_viewport()
        expect(page.locator("td.plan-cell-highlight")).to_have_count(2)
        assert page.evaluate("""() => {
            const cell = document.activeElement;
            const port = cell.closest('.matrix-scroll').getBoundingClientRect();
            const pinnedEnd = Math.max(...[...cell.closest('table').tHead.rows[0].cells]
                .filter(c => getComputedStyle(c).position === 'sticky')
                .map(c => c.getBoundingClientRect().right));
            const r = cell.getBoundingClientRect();
            return window.scrollX === 0 && r.left >= pinnedEnd - 2 && r.right <= port.right + 1
                && r.top >= 0 && r.bottom <= window.innerHeight;
        }"""), width
        assert saved() == before

        issues.get_by_role("button", name="18.01.2027 im Dienstplan anzeigen").click()
        expect(page.locator('th[data-plan-date="2027-01-18"]')).to_be_focused()
        expect(page.locator("td.plan-cell-highlight")).to_have_count(0)
        expect(page.locator("td.plan-date-highlight")).to_have_count(18)
        issues.get_by_role("button", name="24.01.2027 im Dienstplan anzeigen").click()
        expect(page.locator('th[data-plan-date="2027-01-24"]')).to_be_focused()
        undated = issues.locator("li").filter(has_text="Wochenprüfung")
        assert undated.count() > 0
        expect(undated.get_by_role("button")).to_have_count(0)
        assert saved() == before, "Issue navigation changed the stored plan"
        page.locator("input[type=month]").fill("2027-02")
        expect(page.locator(".plan-date-highlight, .plan-cell-highlight")).to_have_count(0)
        expect(issues.get_by_role("button", name="Demo 9 am 29.01.2027 im Dienstplan anzeigen")).to_have_count(0)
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
                    print(f"Conflict navigation passed at {width}px")
        finally:
            server.shutdown()
            worker.join()
