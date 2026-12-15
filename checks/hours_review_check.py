"""Production Vue browser check using synthetic staff; no Laravel or real rosters."""
import json
import os
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright

from coverage_navigation_check import KEY, PUBLIC, URL_PATH, Preview, fixture


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 860})
    page.goto(url)
    page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
    read = lambda: page.evaluate("(key) => localStorage.getItem(key)", KEY)
    seed = fixture(json.loads(read()))
    seed["employees"][0]["absences"] = [
        {"date": "2027-01-03", "kind": "vacation", "creditMinutes": 0},
        {"date": "2027-01-04", "kind": "vacation", "creditMinutes": None},
        {"date": "2027-01-05", "kind": "vacation", "creditMinutes": 75},
    ]
    seed["settings"].update(targetCalendar="weekdays",
                            targetExcludedDates=["2027-01-01", "2027-01-02", "2027-02-01"])
    seed["employees"].append(dict(seed["employees"][0], id="e2", name="Demo 2", absences=[],
                                  weeklyTargetMinutes=None))
    seed["employees"].append(dict(seed["employees"][0], id="e3", name="Demo 3", absences=[],
                                  weeklyTargetMinutes=0))
    seed["shifts"].append(dict(seed["shifts"][0], id="nt", code="NT",
                               start="23:00", end="02:00", breakMinutes=15))
    seed["assignments"].extend([
        dict(id="late", employeeId="e1", date="2027-01-29", shiftId="nt", locked=True),
        dict(id="month", employeeId="e1", date="2027-02-01", shiftId="nt", locked=True),
    ])
    seed["actualWork"] = [
        dict(employeeId="e1", date="2027-01-29", minutes=0),
        dict(employeeId="e1", date="2027-01-02", minutes=42),
        dict(employeeId="e2", date="2027-01-01", minutes=60),
    ]
    page.evaluate("([key, seed]) => localStorage.setItem(key, JSON.stringify(seed))", [KEY, seed])
    page.reload()
    review = page.locator("details").filter(has=page.get_by_text("Stundenaufschlüsselung", exact=True))
    review.locator("summary").click()
    stable = read()
    expect(review.locator("[data-ledger-date]")).to_have_count(5)
    jan29 = review.locator('[data-ledger-date="2027-01-29"]')
    expect(jan29.locator("[data-ledger-plan]")).to_contain_text("AM")
    expect(jan29.locator("[data-ledger-plan]")).to_contain_text("NT")
    expect(jan29.locator("[data-ledger-plan]")).to_contain_text("(+1 Tag)")
    expect(jan29.locator("[data-ledger-plan]")).to_contain_text("2:45")
    expect(jan29.locator("[data-ledger-actual]")).to_have_text("0:00")
    expect(review.locator('[data-ledger-date="2027-01-03"] [data-ledger-credit]')).to_have_text("0:00")
    expect(review.locator('[data-ledger-date="2027-01-04"] [data-ledger-credit]')).to_have_text("Offen")
    expect(review.locator('[data-ledger-date="2027-01-02"] [data-ledger-actual]')).to_have_text("0:42")
    basis = review.get_by_role("group", name="Berechnung der Sollzeit")
    expect(review.locator(".ledger-totals")).to_contain_text("Soll: 120:00")
    expect(basis.locator("[data-target-formula]")).to_contain_text("30:00 h pro Woche × 20 gezählte Tage (Mo–Fr) ÷ 5 = 120:00 h")
    expect(basis.locator("[data-target-exclusions]")).to_have_text("Vom Soll ausgenommene Tage: 01.01.2027")
    expect(review.locator(".ledger-totals")).to_contain_text("Plan: 6:45")
    expect(review.locator(".ledger-totals")).to_contain_text("Urlaub bestätigt: 1:15")
    expect(review.locator(".ledger-totals")).to_contain_text("1 offen")
    if os.getenv("SCHICHT_REVIEW_SCREENSHOT") and width == 1024:
        review.screenshot(path=os.environ["SCHICHT_REVIEW_SCREENSHOT"])
    jump = jan29.get_by_role("button", name="29.01.2027 im Dienstplan anzeigen")
    jump.focus()
    jump.press("Enter")
    expect(page.locator('[data-plan-date="2027-01-29"]')).to_be_focused()
    select = review.get_by_label("Person für die Stundenaufschlüsselung")
    select.select_option("e2")
    expect(review.locator("[data-ledger-date]")).to_have_count(1)
    expect(review.locator("[data-ledger-actual]")).to_have_text("1:00")
    expect(basis).to_contain_text("Keine Wochenstunden hinterlegt.")
    expect(basis.locator("[data-target-formula]")).to_have_count(0)
    select.select_option("e3")
    expect(basis.locator("[data-target-formula]")).to_contain_text("0:00 h pro Woche × 20 gezählte Tage (Mo–Fr) ÷ 5 = 0:00 h")
    select.select_option("e1")
    assert stable == read(), "Viewing, jumping and choosing a person must not alter the draft"
    page.locator("input[type=month]").fill("2027-02")
    expect(review.locator("[data-ledger-date]")).to_have_count(1)
    expect(review.locator('[data-ledger-date="2027-02-01"] [data-ledger-actual]')).to_have_text("Nicht erfasst")
    expect(basis.locator("[data-target-formula]")).to_contain_text("19 gezählte Tage (Mo–Fr) ÷ 5 = 114:00 h")
    expect(basis.locator("[data-target-exclusions]")).to_have_text("Vom Soll ausgenommene Tage: 01.02.2027")
    seed["settings"]["targetCalendar"] = "calendarDays"
    page.evaluate("([key, seed]) => localStorage.setItem(key, JSON.stringify(seed))", [KEY, seed])
    page.reload()
    review.locator("summary").click()
    expect(basis.locator("[data-target-formula]")).to_contain_text("30:00 h pro Woche × 31 Kalendertage ÷ 7 = 132:51 h")
    expect(basis.locator("[data-target-exclusions]")).to_have_count(0)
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
                    print(f"Hours breakdown verified at {width}px")
        finally:
            server.shutdown()
            worker.join()
