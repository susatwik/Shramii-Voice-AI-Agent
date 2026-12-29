"""Capture real database-backed browser workflow; captions, no applicant narration."""
import html,json,os,subprocess,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
BASE=os.getenv("BASE_URL","http://127.0.0.1:8000")
OUT=Path("output/walkthrough").resolve();OUT.mkdir(parents=True,exist_ok=True)
start=time.perf_counter()
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox"])
    context=browser.new_context(viewport={"width":1440,"height":960},record_video_dir=str(OUT),record_video_size={"width":1440,"height":960})
    page=context.new_page()
    def caption(txt,seconds=8):
        page.evaluate("""text=>{let e=document.querySelector('#record-caption');if(!e){e=document.createElement('div');e.id='record-caption';document.body.append(e)}e.textContent=text;Object.assign(e.style,{position:'fixed',bottom:'12px',left:'50%',transform:'translateX(-50%)',padding:'12px 20px',zIndex:99999,maxWidth:'90%',textAlign:'center',background:'#103b35',color:'#fff',borderRadius:'8px',font:'600 16px Arial',pointerEvents:'none'})}""",txt)
        page.wait_for_timeout(seconds*1000)
    def terminal(title,body):
        page.set_content("<html><body style='margin:42px;color:#142c34;background:#f2f6f5;font:20px Arial'><h1>"+html.escape(title)+"</h1><pre style='background:white;border:1px solid #d9e4e2;padding:20px;white-space:pre-wrap;font:17px Consolas;overflow-wrap:anywhere'>"+html.escape(body)+"</pre></body></html>")
    health=page.request.get(BASE+"/health").json();assert health["mode"]=="database"
    ps=subprocess.check_output(["docker","compose","ps"],text=True)
    terminal("01 / Start the mock services","$ docker compose up -d --wait\n"+ps+"\nGET /health: "+json.dumps(health))
    page.wait_for_timeout(10000)
    page.goto(BASE);expect(page.locator("#mVisits")).to_have_text("10")
    caption("10 booked visits • 3 technicians • 4 pre-consented mock waiting customers.",12)
    page.locator("#voice").uncheck()
    page.locator("#visit").select_option("V10");page.locator("#startCall").click()
    caption("02 / A polite call prompt. Browser speech can read English, Hindi or Telugu with a recognized female voice; this headless capture is captioned.",12)
    page.locator("[data-key='1']").click()
    page.locator("#detail").fill("Problem: fridge not cooling; Landmark: school; 11:00-13:00")
    caption("03 / Press 1; review problem, landmark and exact preferred time before sending.",12)
    page.locator("#submit").click();expect(page.locator("#callState")).to_have_text("confirmed")
    expect(page.locator("#mReady")).to_have_text("1")
    caption("04 / Confirmed booking is written to PostgreSQL and the transcript to MongoDB.",12)
    page.locator("#visit").select_option("V01");page.locator("#startCall").click();page.locator("[data-key='7']").click()
    expect(page.locator("#callState")).to_have_text("Try a valid key")
    caption("05 / Invalid key is recorded and the caller is asked to press 1, 2 or 3; reservation is held.",10)
    page.locator("#batch").click();expect(page.locator("#callState")).to_have_text("Batch complete",timeout=45000)
    expect(page.locator("#mReady")).to_have_text("2");expect(page.locator("#mHuman")).to_have_text("8");expect(page.locator("#mWaiting")).to_have_text("1")
    caption("06 / Automatic mock-call batch: unanswered, contradiction, vague time, full slot, urgent hazard, unknown price, opt-out.",15)
    page.locator("#schedule").scroll_into_view_if_needed()
    caption("07 / Three technicians; only two dispatchable visits, including one pre-consented waitlist allocation.",12)
    page.locator("#results").scroll_into_view_if_needed();page.locator("#results details").first.evaluate("(e)=>e.open=true")
    caption("08 / Each recorded response has structured details, disposition, one-line reason, and a request ID.",12)
    page.locator("#faq").scroll_into_view_if_needed();page.locator("#faq").fill("inspection charge");page.locator("#ask").click()
    expect(page.locator("#faqAnswer")).to_contain_text("INR 199")
    caption("09 / RAG answers only from the authored FAQ/price list. Unknown repair cost is sent to a human.",10)
    sql=subprocess.check_output([os.sys.executable,"-m","scripts.verify_databases"],text=True)
    terminal("10 / Database verification",sql.splitlines()[0]+"\n\n"+sql.splitlines()[1][:2200])
    page.wait_for_timeout(12_000)
    terminal("11 / Actual regression and persistence results",Path("output/test_results.txt").read_text(encoding="utf-8")+"\n\n"+sql.splitlines()[0]+"\n\nAll data is synthetic. No real calls or personal details. Voice/device capabilities vary. Applicant narration is not included in this automated capture.")
    page.wait_for_timeout(14_000)
    video=page.video
    context.close()
    path=Path(video.path());browser.close()
    path.rename(OUT/"Shramii_Walkthrough.webm")
elapsed=time.perf_counter()-start
assert elapsed<180,elapsed
print(f"Recorded: {elapsed:.1f}s (capture upper bound), {(OUT/'Shramii_Walkthrough.webm').stat().st_size} bytes")
