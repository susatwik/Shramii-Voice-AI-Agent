import json,os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
base=os.getenv("BASE_URL","http://127.0.0.1:8000")
out=Path("output");out.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1440,"height":1000})
    errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
    page.goto(base);expect(page.locator("#mVisits")).to_have_text("10",timeout=10000)
    page.locator("#voice").uncheck()
    page.locator("#startCall").click();page.locator("[data-key='7']").click();page.locator("#submit").click()
    page.locator("#results").get_by_text("V01 · wrong key",exact=True).wait_for(timeout=10000)
    page.locator("#batch").click();expect(page.locator("#callState")).to_have_text("Batch complete",timeout=45000)
    assert page.locator("#mReady").inner_text()=="2"
    assert page.locator("#mHuman").inner_text()=="8"
    assert page.locator("#mWaiting").inner_text()=="1"
    page.locator("#faq").fill("How much is the inspection charge?")
    page.locator("#ask").click();expect(page.locator("#faqAnswer")).to_contain_text("INR 199")
    page.screenshot(path=str(out/"dashboard_desktop.png"),full_page=True)
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.screenshot(path=str(out/"dashboard_mobile.png"),full_page=True)
    assert not errors,errors
    print(json.dumps({"browser":"Chromium","desktop":True,"mobile":True,"overflow":False,"page_errors":errors,"manual_keypad":True,"automated_batch":True,"faq":True,"ready":2,"human":8,"waitlist":1,"physical_microphone":"not verified"}))
    browser.close()
