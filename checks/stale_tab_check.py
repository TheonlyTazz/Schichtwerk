"""Verify that sequential edits in two tabs cannot overwrite a newer browser draft."""
import json
import os
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright

from coverage_navigation_check import KEY, PUBLIC, URL_PATH, Preview, fixture


def check(browser, url, width):
    context = browser.new_context(viewport={"width": width, "height": 820})
    try:
        first = context.new_page()
        first.goto(url)
        first.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        current = lambda: first.evaluate("(key) => localStorage.getItem(key)", KEY)
        data = fixture(json.loads(current()))
        data["actualWork"] = [{"employeeId": data["employees"][0]["id"], "date": "2027-01-03", "minutes": 0}]
        first.evaluate("([key,data]) => localStorage.setItem(key,JSON.stringify(data))", [KEY, data])
        first.reload()
        second = context.new_page()
        second.goto(url)
        month = lambda page: page.locator('input[type="month"]')
        expect(month(first)).to_have_value(data["month"])
        expect(month(second)).to_have_value(data["month"])
        month(first).fill("2027-02")
        expect(first.get_by_text("Entwurf gespeichert")).to_be_visible()
        newer = current()
        assert json.loads(newer)["month"] == "2027-02"

        warning = second.get_by_role("alert").filter(has_text="in einem anderen Tab geändert")
        month(second).fill("2027-03")
        expect(warning).to_be_visible()
        expect(month(second)).to_have_value(data["month"])
        assert current() == newer

        upload = second.locator('input[type="file"]')
        upload.set_input_files(dict(name="plankopie.json", mimeType="application/json",
                                    buffer=json.dumps(data).encode()))
        expect(warning).to_be_visible()
        expect(second.get_by_role("button", name="Import", exact=True)).to_be_enabled()
        assert current() == newer

        requests = []
        second.on("request", lambda request: requests.append(request.url)
                  if request.url.endswith("/api/matrix/optimize") else None)
        second.get_by_role("button", name="Optimieren", exact=True).click()
        expect(warning).to_be_visible()
        assert not requests and current() == newer
        if width == 1024 and (target := os.getenv("SCHICHT_STALE_TAB_SCREENSHOT")):
            warning.screenshot(path=target)

        second.reload()
        expect(month(second)).to_have_value("2027-02")
        assert current() == newer
        month(second).fill("2027-03")
        expect(second.get_by_text("Entwurf gespeichert")).to_be_visible()
        saved = json.loads(current())
        assert saved["month"] == "2027-03"
        assert saved["assignments"] == data["assignments"]
        assert saved["actualWork"] == data["actualWork"]
    finally:
        context.close()


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Preview, directory=PUBLIC)) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
                for width in (390, 1024):
                    check(browser, f"http://127.0.0.1:{server.server_port}{URL_PATH}", width)
                    print(f"Verified that stale tabs cannot overwrite newer saved edits at {width}px.")
        finally:
            server.shutdown()
            worker.join()
