"""Browser regression: recover only from a validated, confirmed local backup."""
import copy
import json
import os
import threading
from functools import partial
from http.server import ThreadingHTTPServer

from playwright.sync_api import expect, sync_playwright

from coverage_navigation_check import KEY, PUBLIC, URL_PATH, Preview, fixture


def check(browser, url, width):
    broken = '{"fixture":"beschädigte Testdaten"\n'
    page = browser.new_page(viewport={"width": width, "height": 820}, accept_downloads=True)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(url)
        page.wait_for_function("(key) => localStorage.getItem(key) !== null", arg=KEY)
        current = lambda: page.evaluate("(key) => localStorage.getItem(key)", KEY)
        data = fixture(json.loads(current()))
        data["actualWork"] = [{"employeeId": data["employees"][0]["id"], "date": "2027-01-03", "minutes": 0}]
        data["assignments"][0]["locked"] = True
        page.evaluate("([key,value]) => localStorage.setItem(key,value)", [KEY, broken])
        page.reload()
        recovery = page.get_by_role("region", name="Dienstplan wiederherstellen")
        expect(recovery).to_be_visible()
        expect(page.get_by_role("button", name="Import", exact=True)).to_be_disabled()
        assert current() == broken
        if width == 1024 and (target := os.getenv("SCHICHT_RECOVERY_SCREENSHOT")):
            recovery.screenshot(path=target)
        with page.expect_download() as downloaded:
            recovery.get_by_role("button", name="Browserdaten sichern").press("Enter")
        assert downloaded.value.path().read_bytes() == broken.encode()
        assert current() == broken

        def payload(value):
            return dict(name="test-sicherung.json", mimeType="application/json", buffer=value.encode())

        pick = recovery.get_by_role("button", name="JSON-Sicherung auswählen")
        with page.expect_file_chooser() as chooser:
            pick.press("Enter")
        chooser.value.set_files(payload("{not JSON"))
        expect(recovery).to_contain_text("kein lesbares JSON")
        assert current() == broken
        schema_error = copy.deepcopy(data)
        schema_error["schemaVersion"] = 9999
        schema_error.pop("actualWork")
        file_input = page.locator('input[type="file"]')
        file_input.set_input_files(payload(json.dumps(schema_error)))
        expect(recovery).to_contain_text("Version")
        assert current() == broken

        dialogs = []
        page.once("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
        file_input.set_input_files(payload(json.dumps(data)))
        expect(pick).to_be_enabled()
        assert dialogs and "Jetzt wiederherstellen?" in dialogs[-1]
        assert current() == broken

        page.once("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.accept()))
        file_input.set_input_files(payload(json.dumps(data)))
        expect(recovery).to_have_count(0)
        expect(page.get_by_text("Dienstplan aus Sicherung wiederhergestellt.")).to_be_visible()
        expect(page.get_by_role("button", name="Import", exact=True)).to_be_enabled()
        restored = json.loads(current())
        for field in ("employees", "actualWork", "rules", "assignments", "month"):
            assert restored[field] == data[field], field
        page.reload()
        expect(recovery).to_have_count(0)
        expect(page.get_by_role("heading", name="Dienstplan", exact=True)).to_be_visible()
        assert json.loads(current()) == restored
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
                    print(f"Verified backup recovery and non-destructive invalid/cancel paths at {width}px.")
        finally:
            server.shutdown()
            worker.join()
