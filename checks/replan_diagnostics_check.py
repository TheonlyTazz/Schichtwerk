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


def check(browser, url):
    page = browser.new_page(viewport={"width": 390, "height": 820})
    page.goto(url)
    page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
    state = lambda: page.evaluate("(key) => localStorage.getItem(key)", KEY)
    seed = fixture(json.loads(state()))
    seed["rules"][0].update(min=1, dates=["2027-01-01"])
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
    plan.select_option("2027-01-02")
    optimize.click()
    expect(diagnostics).to_contain_text("2027-01-01")
    expect(diagnostics).to_contain_text("Der Tag liegt vor dem Stichtag")
    assert initial == state()
    plan.select_option("")
    optimize.click()
    expect(diagnostics).to_have_count(0)
    page.wait_for_function("key => JSON.parse(localStorage.getItem(key)).assignments"
                           ".some(a => a.date === '2027-01-01')", arg=KEY)

    seed["employees"][0]["absences"] = [{"date": "2027-01-03", "kind": "vacation", "creditMinutes": None}]
    initial = set_fixture()
    plan.select_option("2027-01-04")
    optimize.click()
    expect(diagnostics).to_contain_text(
        "Demo 1: 2027-01-03: Einsatz vor dem Stichtag AM ist nicht zulässig. Urlaub")
    assert initial == state()
    page.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(PlannerPreview, directory=PUBLIC)) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
                check(browser, f"http://127.0.0.1:{server.server_port}{URL_PATH}")
                print("Protected-date diagnostics, no draft mutation and successful replan verified in Chromium.")
        finally:
            server.shutdown()
            worker.join()
