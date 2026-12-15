"""Configure grouped daily staffing through the built UI and solve over HTTP.

Run with PYTHONPATH=. after building the frontend. Requires Playwright Chromium.
Every staff identifier, role, time and assignment in this fixture is fictional.
"""
import json
import os
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright

from coverage_navigation_check import KEY, PUBLIC, URL_PATH, fixture
from replan_diagnostics_check import PlannerPreview


def staff_fixture(initial):
    state = fixture(initial)
    constraints = state["roles"][0]["constraints"]
    state["roles"] = [
        dict(id=r, name=label, constraints=constraints)
        for r, label in [
            ("open", "Früh"), ("qualified", "Zusatzfreigabe"),
            ("short", "Kurzer Frühdienst"), ("learner", "Ausbildung"),
        ]
    ]
    state["employees"] = [
        dict(id=f"p{index}", name=f"Demo {index}", active=True, roleIds=roles,
             weeklyTargetMinutes=None, constraints=constraints, unavailableDates=[],
             absences=[], offWeekendAnchor=None)
        for index, roles in enumerate([
            ["open", "qualified"], ["open", "qualified"], ["open"], ["open"],
            ["short"], ["short"], ["learner"],
        ], 1)
    ]
    state["shifts"] = [
        dict(id=ident, code=code, name=label, allRoles=False, roleIds=[role],
             start=start, end=end, breakMinutes=0, planRow="Operativ", companionShiftIds=[])
        for ident, code, label, role, start, end in [
            ("standard", "A", "Frühdienst", "open", "08:00", "12:00"),
            ("alternate", "B", "Ersatzdienst", "qualified", "09:00", "12:00"),
            ("short", "C", "Kurzer Frühdienst", "short", "08:00", "11:00"),
            ("late", "S", "Separater Spätdienst", "open", "13:00", "16:00"),
            ("learner", "D", "Lernschicht", "learner", "09:00", "12:00"),
        ]
    ]
    state["assignments"] = [
        dict(id="locked-demo", employeeId="p7", shiftId="learner", date="2027-01-01", locked=True),
    ]
    state["rules"] = []
    state["settings"].update(targetCalendar="weekdays", targetExcludedDates=["2027-01-01"], objective="demand")
    return state


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 820})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        read = lambda: page.evaluate("(key) => JSON.parse(localStorage.getItem(key))", KEY)

        def load(state):
            page.evaluate("([key,data]) => localStorage.setItem(key,JSON.stringify(data))", [KEY, state])
            page.reload()

        load(staff_fixture(read()))
        page.get_by_role("button", name="Regelmatrix", exact=True).click()
        example = page.locator("summary").filter(has_text="2+1 Küchenplätze einrichten")
        before = read()
        example.focus()
        example.press("Enter")
        expect(example.locator("..")).to_contain_text("drei verschiedene Personen")
        assert read() == before, "Opening the example must not change any rules"
        if width == 1024 and (image := os.getenv("SCHICHT_GUIDE_SCREENSHOT")):
            example.locator("..").screenshot(path=image)
        for name, count, roles, shifts in [
            ("2 lange Frühplätze", 2, ["open", "qualified"], ["standard", "alternate"]),
            ("1 kurzer Frühplatz", 1, ["short"], ["short"]),
        ]:
            page.get_by_role("button", name="+ Regel", exact=True).click()
            editor = page.locator(".editor-card")
            editor.get_by_label("Name", exact=True).fill(name)
            editor.get_by_label("Minimum (optional)", exact=True).fill(str(count))
            editor.get_by_label("Rollenfilter").select_option(roles)
            editor.get_by_label("Schichtfilter").select_option(shifts)
            editor.get_by_label("Besetzungsgruppe (optional)").fill("demo-kueche")
            editor.get_by_role("button", name="Speichern", exact=True).click()
            expect(editor).to_have_count(0)
        rules = read()["rules"]
        assert [(r["min"], r["max"], r["dates"], r["weekdays"], r["staffingGroup"]) for r in rules] == [
            (n, None, [], list(range(1, 8)), "demo-kueche") for n in (2, 1)
        ]
        page.get_by_role("button", name="Dienstplan", exact=True).click()
        optimize = page.get_by_role("button", name="Optimieren", exact=True)
        optimize.click()
        page.wait_for_function("(key) => JSON.parse(localStorage.getItem(key)).assignments.length === 94",
                               arg=KEY, timeout=30000)
        good = read()
        for day in range(1, 32):
            date = f"2027-01-{day:02d}"
            work = [a for a in good["assignments"] if a["date"] == date and a["shiftId"] != "learner"]
            assert len({a["employeeId"] for a in work}) == len(work) == 3, (date, work)
            assert sum(a["shiftId"] in {"standard", "alternate"} for a in work) == 2, work
            assert sum(a["shiftId"] == "short" for a in work) == 1, work
            assert all(a["shiftId"] != "late" for a in work), work
            assert all(a["employeeId"] in {"p1", "p2"} for a in work if a["shiftId"] == "alternate"), work
        assert any(a["shiftId"] == "alternate" for a in good["assignments"]), "Exercise replacement eligibility"
        assert any(a["id"] == "locked-demo" and a["locked"] for a in good["assignments"])
        coverage = page.locator("details").filter(has=page.locator("summary").filter(has_text="Tagesbesetzung"))
        expect(coverage.locator("summary")).to_have_text("Tagesbesetzung · keine Lücken")
        coverage.locator("summary").click()
        coverage.get_by_label("Erfüllte Mindestregeln mit anzeigen").check()
        for date in ("2027-01-01", "2027-01-02", "2027-01-03"):
            expect(coverage.locator(".coverage-day").filter(has=page.locator(f'time[datetime="{date}"]'))).to_contain_text("3 von 3")

        for person in good["employees"]:
            if "short" in person["roleIds"]:
                person["absences"] = [dict(date="2027-01-01", kind="dayOff", creditMinutes=None)]
        good["assignments"] = [a for a in good["assignments"]
                               if (a["date"], a["shiftId"]) != ("2027-01-01", "short")]
        good["assignments"].append(dict(id="late-decoy", employeeId="p3", shiftId="late",
                                        date="2027-01-01", locked=True))
        load(good)
        before = read()
        optimize.click()
        conflict = page.locator("section.settings-card").filter(has=page.get_by_role(
            "heading", name="Warum kein Plan gefunden wurde"))
        expect(conflict).to_contain_text("2027-01-01")
        expect(conflict).to_contain_text("1 kurzer Frühplatz: mindestens 1 Person benötigt, höchstens 0 Personen möglich")
        assert read() == before, "Infeasible run must preserve the draft"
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
                    print(f"Verified 2+1 setup, January coverage, limited substitutions and an infeasible day at {width}px.")
        finally:
            server.shutdown()
            worker.join()
