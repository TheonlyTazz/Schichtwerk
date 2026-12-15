"""Browser check for an explicitly saved clock-interval calculation, using synthetic data."""
import json
import os
import subprocess
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright
from coverage_navigation_check import KEY, PUBLIC, URL_PATH, Preview, fixture


def check(browser, url, width):
    page = browser.new_page(viewport={"width": width, "height": 820}, locale="de-DE", accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        read = lambda: json.loads(page.evaluate("(key) => localStorage.getItem(key)", KEY))
        seed = fixture(read())
        seed["actualWork"] = [dict(date="2027-01-19", employeeId="e1", minutes=0)]
        page.evaluate("([key,data]) => localStorage.setItem(key,JSON.stringify(data))", [KEY, seed])
        page.reload()
        panel = page.locator("details").filter(has=page.get_by_text("Ist-Arbeitszeit erfassen", exact=True))
        panel.locator(":scope > summary").click()
        day = panel.locator("#actual-date")
        duration = panel.locator("#actual-duration")
        day.select_option("2027-01-20")
        calculator = panel.locator(".actual-time-calculator")
        calculator.locator("summary").click()
        apply = calculator.get_by_role("button", name="Nettozeit ins Feld übernehmen")
        before = read()
        calculator.get_by_label("Beginn", exact=True).fill("05:45")
        calculator.get_by_label("Ende", exact=True).fill("14:15")
        expect(apply).to_be_disabled()
        calculator.get_by_label("Pause (Minuten)").fill("60")
        expect(calculator.get_by_role("status")).to_contain_text("8:30 Std. minus 1:00 Std. Pause = 7:30 Std. netto")
        if width == 1024 and (image := os.getenv("SCHICHT_CALCULATOR_SCREENSHOT")):
            calculator.screenshot(path=image)
        apply.press("Enter")
        expect(duration).to_be_focused()
        expect(duration).to_have_value("7:30")
        assert read() == before, "Calculation and transfer must not save the entry"
        with page.expect_download() as downloaded:
            panel.get_by_role("button", name="Ist-Stundenzettel als PDF").click()
        before_pdf = subprocess.check_output(["pdftotext","-layout",str(downloaded.value.path()),"-"],text=True)
        assert "7:30" not in before_pdf
        duration.press("Enter")
        saved = read()
        assert saved["actualWork"] == before["actualWork"] + [dict(date="2027-01-20", employeeId="e1", minutes=450)]
        assert saved["assignments"] == before["assignments"]

        day.select_option("2027-01-21")
        expect(calculator).not_to_have_attribute("open", "")
        calculator.locator("summary").click()
        expect(calculator.get_by_label("Beginn", exact=True)).to_have_value("")
        expect(calculator.get_by_label("Pause (Minuten)")).to_have_value("")
        expect(duration).to_have_value("")
        calculator.get_by_label("Beginn", exact=True).fill("23:00")
        calculator.get_by_label("Ende", exact=True).fill("03:15")
        calculator.get_by_label("Pause (Minuten)").fill("45")
        expect(calculator.get_by_role("status")).to_contain_text("Das Ende muss nach dem Beginn liegen")
        expect(apply).to_be_disabled()
        calculator.get_by_label("Ende am Folgetag").check()
        expect(calculator.get_by_role("status")).to_contain_text("3:30 Std. netto")
        calculator.get_by_label("Pause (Minuten)").fill("300")
        expect(calculator.get_by_role("status")).to_contain_text("Die Pause darf nicht länger sein")
        expect(apply).to_be_disabled()
        calculator.get_by_label("Pause (Minuten)").fill("0")
        expect(calculator.get_by_role("status")).to_contain_text("4:15 Std. netto")
        assert read() == saved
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
                    print(f"Verified times, explicit overnight, PDF isolation and manual save at {width}px.")
        finally:
            server.shutdown()
            worker.join()
