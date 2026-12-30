import json,os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
base=os.getenv("BASE_URL","http://127.0.0.1:8000")
out=Path("output");out.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox"])
    page=browser.new_page(viewport={"width":1440,"height":1000})
    errors=[];page.on("pageerror",lambda error:errors.append(str(error)))
    # Mock only the operating-system voice interface: check selection, not audible quality.
    page.add_init_script("""window.__spoken=[];window.__onlinePlayed=[];window.Audio=function(url){this.play=()=>{window.__onlinePlayed.push(url);return Promise.resolve()};this.pause=()=>{}};const voices=[{name:'Microsoft David',lang:'en-US',voiceURI:'male'},{name:'Microsoft Zira',lang:'en-US',voiceURI:'female'},{name:'Microsoft Mohan',lang:'te-IN',voiceURI:'male-te'}];Object.defineProperty(window,'speechSynthesis',{value:{getVoices:()=>voices,addEventListener:()=>{},cancel:()=>{},speak:u=>window.__spoken.push({voice:u.voice.voiceURI,text:u.text})}});window.SpeechSynthesisUtterance=function(text){this.text=text};""")
    page.goto(base);expect(page.locator("#mVisits")).to_have_text("10",timeout=10000)
    assert page.locator("[data-key]").count()==12
    expect(page.locator("#femaleVoice")).to_have_value("female")
    page.locator("#startCall").click()
    assert page.evaluate("window.__spoken.at(-1).voice")=="female"
    # Simulate systems with no Hindi or Telugu female voices. Test online selection
    # and playback dispatch without contacting external voice providers.
    online_requests=[]
    def mock_voice(route):
        online_requests.append(route.request.post_data_json)
        route.fulfill(status=200,content_type="audio/mpeg",body=b"mock-audio")
    page.route("**/api/voice",mock_voice)
    for count,(language,word) in enumerate((("te","నమస్కారం"),("hi","नमस्ते")),1):
        page.locator("#language").select_option(language+"-IN")
        expect(page.locator("#femaleVoice")).to_have_value("online-"+language)
        page.locator("#startCall").click()
        page.wait_for_function("n=>window.__onlinePlayed.length===n",arg=count)
        assert online_requests[-1]["language"]==language
        assert word in online_requests[-1]["text"]
    assert [x["language"] for x in online_requests]==["te","hi"]
    page.locator("#language").select_option("en-IN")
    page.locator("#evaluate").click()
    expect(page.locator("#evaluationSummary")).to_contain_text("10 / 10 cases passed")
    assert page.locator("#evaluation .tag.pass").count()==10
    page.locator("#voice").uncheck()
    page.locator("#startCall").click();page.locator("[data-key='7']").click()
    expect(page.locator("#callState")).to_have_text("Try a valid key")
    expect(page.locator("#chat")).to_contain_text("Please press 1 to confirm")
    expect(page.locator("#latestJson")).to_contain_text("invalid_key")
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
    print(json.dumps({"browser":"Chromium","desktop":True,"mobile":True,"overflow":False,"page_errors":errors,"manual_keypad":True,"automated_batch":True,"faq":True,"ready":2,"human":8,"waitlist":1,"physical_microphone":"not verified","female_voice_selection_mocked":True,"audible_voice":"not verified","telugu_prompt":True,"online_hindi_playback_mocked":True,"online_telugu_playback_mocked":True,"dial_keys":12,"isolated_cases_passed":10}))
    browser.close()
