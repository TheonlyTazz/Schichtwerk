"""Verify the production Vue UI with the real solver on a synthetic fixture.

Build application first. Requires Playwright Chromium (or CHROMIUM_EXECUTABLE).
The local harness supplies the page shell and routes API calls to Python, not Laravel.
"""
import json
import os
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright

from coverage_navigation_check import KEY, PUBLIC, URL_PATH, Preview, fixture
from docker.solver.server import MatrixHandler


class PlannerPreview(Preview):
    reply = MatrixHandler.reply

    def do_POST(self):
        # The production API allows the app's fixed origin; this fixture uses a
        # random loopback port to avoid collisions. No external traffic.
        del self.headers["Origin"]
        MatrixHandler.do_POST(self)


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 820})
    page.goto(url)
    page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
    state = lambda: page.evaluate("(key) => localStorage.getItem(key)", KEY)
    seed = fixture(json.loads(state()))
    seed["rules"][0].update(name="Küchenbesetzung", min=1, dates=["2027-01-29"])
    seed["assignments"][0].update(date="2027-01-03", locked=False)

    def set_fixture():
        page.evaluate("([key, data]) => localStorage.setItem(key, JSON.stringify(data))", [KEY, seed])
        page.reload()
        return state()

    plan = page.get_by_label("Planungszeitraum")
    optimize = page.get_by_role("button", name="Optimieren", exact=True)
    diagnostics = page.locator("section.settings-card").filter(has=page.get_by_role(
        "heading", name="Warum kein Plan gefunden wurde"))

    initial = set_fixture()
    plan.select_option("2027-01-30")
    optimize.click()
    expect(diagnostics).to_contain_text("2027-01-29")
    expect(diagnostics).to_contain_text("Der Tag liegt vor dem Stichtag")
    jump = diagnostics.get_by_role("button", name="29.01.2027 im Dienstplan anzeigen")
    jump.focus()
    jump.press("Enter")
    expect(page.locator('[data-plan-date="2027-01-29"]')).to_be_focused()
    expect(page.locator(".assignment-grid td.plan-date-highlight")).to_have_count(1)
    assert page.evaluate("""() => {
        const c = document.activeElement;
        const stickyEnd = Math.max(...[...c.closest('tr').cells]
            .filter(cell => getComputedStyle(cell).position === 'sticky')
            .map(cell => cell.getBoundingClientRect().right));
        const viewport = c.closest('.matrix-scroll').getBoundingClientRect();
        const header = c.getBoundingClientRect();
        return window.scrollX === 0 && header.left >= stickyEnd - 2 && header.right <= viewport.right + 1;
    }"""), width
    assert initial == state()
    plan.select_option("")
    optimize.click()
    expect(diagnostics).to_have_count(0)
    page.wait_for_function("key => JSON.parse(localStorage.getItem(key)).assignments"
                           ".some(a => a.date === '2027-01-29')", arg=KEY)

    seed["employees"][0]["absences"] = [{"date": "2027-01-03", "kind": "vacation", "creditMinutes": None}]
    initial = set_fixture()
    plan.select_option("2027-01-04")
    optimize.click()
    expect(diagnostics).to_contain_text(
        "Demo 1: 2027-01-03: Einsatz vor dem Stichtag AM ist nicht zulässig. Urlaub")
    diagnostics.get_by_role("button", name="03.01.2027 im Dienstplan anzeigen").click()
    expect(page.locator('[data-plan-date="2027-01-03"]')).to_be_focused()
    assert initial == state()

    # Undated and impossible-date issues stay readable without offering a dead jump.
    page.route("**/api/matrix/optimize", lambda route: route.fulfill(json={
        "status": "infeasible", "issues": [
            {"message": "Monatsweiter Konflikt"},
            {"message": "Ungültiges Datum", "date": "2027-01-32"},
        ],
    }))
    optimize.click()
    expect(diagnostics).to_contain_text("Monatsweiter Konflikt")
    expect(diagnostics).to_contain_text("Ungültiges Datum")
    expect(diagnostics.get_by_role("button")).to_have_count(0)
    assert initial == state()
    page.locator("input[type=month]").fill("2027-02")
    expect(diagnostics).to_have_count(0)
    expect(page.locator(".plan-date-highlight")).to_have_count(0)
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
                    print(f"Protected-date diagnostics, grid navigation and successful replan verified at {width}px.")
        finally:
            server.shutdown()
            worker.join()
