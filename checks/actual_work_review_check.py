"""Browser regression for planned dates missing an explicit actual-hours entry.
Build the frontend first and set CHROMIUM_EXECUTABLE for Python Playwright.
"""
import os, json, threading
from functools import partial
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
from coverage_navigation_check import Preview, PUBLIC, URL_PATH, KEY, fixture
with ThreadingHTTPServer(("127.0.0.1",0),partial(Preview,directory=PUBLIC)) as server, sync_playwright() as p:
    threading.Thread(target=server.serve_forever,daemon=True).start()
    browser=p.chromium.launch(executable_path=os.environ["CHROMIUM_EXECUTABLE"])
    page=browser.new_page(viewport={"width":390,"height":920})
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(f"http://127.0.0.1:{server.server_port}{URL_PATH}")
    page.wait_for_function("(key)=>localStorage.getItem(key)!==null",arg=KEY)
    read=lambda: json.loads(page.evaluate("(key)=>localStorage.getItem(key)",KEY))
    state=fixture(read())
    state["assignments"]=[dict(id=f"shift{i}",employeeId="e1",shiftId="am",date=f"2027-01-{i:02}",locked=True) for i in (27,29,30)]
    state["actualWork"]=[dict(employeeId="e1",date="2027-01-30",minutes=0)]
    initial_assignment=state["assignments"].copy()
    page.evaluate("([key,data])=>localStorage.setItem(key,JSON.stringify(data))",[KEY,state])
    page.reload()
    panel=page.locator("details").filter(has=page.get_by_text("Ist-Arbeitszeit erfassen",exact=True))
    panel.locator("summary").first.click()
    panel.get_by_text("2 geplante Tage ohne Ist-Eintrag",exact=True).click()
    assert panel.get_by_role("button",name="Ist-Zeit am 30.01.2027 erfassen").count()==0
    assert panel.get_by_role("button",name="Ist-Zeit am 30.01.2027 bearbeiten").count()==1
    saved=read()
    panel.get_by_role("button",name="Ist-Zeit am 29.01.2027 erfassen").press("Enter")
    assert page.locator("#actual-date").input_value()=="2027-01-29"
    assert page.locator("#actual-duration:focus").count()==1
    assert read()==saved and page.locator("#actual-duration").input_value()==""
    page.locator("#actual-duration").fill("0:00")
    page.locator("#actual-duration").press("Enter")
    assert panel.get_by_text("1 geplanter Tag ohne Ist-Eintrag",exact=True).count()==1
    assert len(read()["actualWork"])==2 and read()["assignments"]==initial_assignment
    panel.get_by_role("button",name="Ist-Zeit am 29.01.2027 bearbeiten").click()
    assert page.locator("#actual-duration:focus").input_value()=="0:00"
    panel.get_by_role("button",name="Ist-Eintrag entfernen").click()
    assert panel.get_by_text("2 geplante Tage ohne Ist-Eintrag",exact=True).count()==1
    page.locator("input[type=month]").fill("2027-02")
    assert panel.get_by_text("geplante Tage ohne Ist-Eintrag").count()==0
    assert read()["assignments"]==initial_assignment
    assert not errors,errors
    print("Actual-work review browser: focus, zero vs missing, removal, month isolation, locks passed")
