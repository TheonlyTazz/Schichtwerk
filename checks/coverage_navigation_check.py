"""Smoke-test the built Vue planner using fictional staff.

Run application/npm ci and npm run build in application first.
Requires Python Playwright and its Chromium (or set CHROMIUM_EXECUTABLE).
No Laravel, solver, or external service is contacted.
"""
import json
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

PUBLIC = Path(__file__).resolve().parents[1] / "application/public"
URL_PATH = "/coverage-navigation-check"
KEY = "schichtwerk.matrix.v2"
DATES = ["2027-01-29", "2027-01-01", "2027-01-18"]


def preview_html():
    asset = json.loads((PUBLIC / "build/manifest.json").read_text())["resources/js/app.ts"]
    css = "".join(f'<link rel="stylesheet" href="/build/{path}">' for path in asset["css"])
    inertia = json.dumps(dict(component="Home", props={}, url=URL_PATH, version=None,
                              clearHistory=False, encryptHistory=False))
    return (f'<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'{css}<script type="application/json" data-page="app">{inertia}</script>'
            f'<div id="app"></div><script type="module" src="/build/{asset["file"]}"></script>').encode()


class Preview(SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path != URL_PATH:
            return super().do_GET()
        body = preview_html()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def fixture(state):
    return dict(
        state, month="2027-01",
        employees=[dict(id="e1", name="Demo 1", active=True, roleIds=["role-1"],
                        weeklyTargetMinutes=1800, constraints=state["roles"][0]["constraints"],
                        unavailableDates=[], absences=[], offWeekendAnchor=None)],
        shifts=[dict(id="am", name="Beispieldienst", code="AM", start="08:00", end="12:00",
                     breakMinutes=0, allRoles=True, roleIds=[], planRow="Operativ", companionShiftIds=[])],
        rules=[dict(id="demo", name="Mindestens zwei Personen", scope="day", metric="employees",
                    staffingGroup=None, min=2, max=None, enabled=True, roleIds=[], shiftIds=["am"],
                    weekdays=list(range(1, 8)), dates=DATES)],
        assignments=[dict(id="fixed1", employeeId="e1", shiftId="am", date=DATES[0], locked=True)],
    )


def check_viewport(browser, url, width):
    page = browser.new_page(viewport=dict(width=width, height=820))
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        read_state = lambda: page.evaluate("(key) => localStorage.getItem(key)", KEY)
        page.evaluate("([key, data]) => localStorage.setItem(key, JSON.stringify(data))",
                      [KEY, fixture(json.loads(read_state()))])
        page.reload()
        section = page.locator("details").filter(has_text="Tagesbesetzung")
        section.locator("summary").click()
        saved = read_state()
        assert section.get_by_role("button", name="im Dienstplan anzeigen").count() == len(DATES)
        for date in DATES:
            button = section.locator("section").filter(
                has=page.locator(f'time[datetime="{date}"]')).get_by_role("button")
            if date.endswith("-01"):
                button.focus()
                button.press("Enter")
            else:
                button.click()
            assert page.locator(f'[data-plan-date="{date}"]:focus').count() == 1
            assert page.locator(".assignment-grid td.plan-date-highlight").count() == 1
            assert page.evaluate("""() => {
                const header = document.activeElement;
                const cell = header.getBoundingClientRect();
                const viewport = header.closest('.matrix-scroll').getBoundingClientRect();
                const pinned = [...header.closest('tr').cells]
                    .filter(c => getComputedStyle(c).position === 'sticky')
                    .map(c => c.getBoundingClientRect().right);
                return window.scrollX === 0 && cell.left >= Math.max(...pinned) - 2
                    && cell.right <= viewport.right + 1 && cell.top >= 0
                    && cell.bottom <= window.innerHeight;
            }"""), (width, date)
        assert saved == read_state(), "Date navigation must not alter the draft"
        column_names = page.locator(".assignment-grid thead th").evaluate_all(
            "(headers) => headers.slice(0, 4).map(h => h.firstChild.textContent.trim())")
        assert column_names == ["Mitarbeitende", "Soll", "Plan", "Dienstfrei"]
        page.locator("input[type=month]").fill("2027-02")
        assert page.locator(".plan-date-highlight").count() == 0
        assert not errors, errors
    finally:
        page.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Preview, directory=PUBLIC)) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}{URL_PATH}"
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
                for width in (390, 1024, 1440):
                    check_viewport(browser, url, width)
                    print(f"Coverage navigation passed at {width}px")
        finally:
            server.shutdown()
            worker.join()
