"""Local-only voice simulator API; explicit DB mode for the assessment demo."""
import os, json, threading
from typing import Literal
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import date,timedelta
from fastapi import FastAPI,HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse,Response
from pydantic import BaseModel,Field
from agent import GRAPH,SLOTS,PROMPT,retrieve
from demo import SCENARIOS,evaluate_cases
from responses import REPLIES
from voice import approved_text,synthesize

DB_MODE=os.getenv("SHRAMII_MODE","graph")=="database"
ROOT=Path(__file__).parent
lock=threading.RLock()

class CallInput(BaseModel):
    visit_id:str=Field(pattern=r"^V\d{2}$")
    request_id:str=Field(min_length=1,max_length=128)
    key:str=Field(default="",max_length=8)
    text:str=Field(default="",max_length=2000)
    no_answer:bool=False
    response_language:Literal["en","hi","te"]="en"
    invalid_attempt:int=Field(default=1,ge=1,le=3)

def baseline():
    return [{"id":f"V{i:02}","customer_id":f"C{i:02}","name":f"Mock customer {i}","status":"reserved","do_not_call":False,
             "technician_id":f"T{(i-1)//4+1}","slot":SLOTS[(i-1)%4],"dispatchable":False} for i in range(1,11)]

visits=baseline(); calls=[]; waiting=[{"customer_id":f"C{i:02}","name":f"Mock customer {i}","priority":i-10,"preferred_slot":SLOTS[(i-11)%4],"allocated_visit_id":None,"opted_in":True} for i in range(11,15)]

@asynccontextmanager
async def lifespan(app):
    if DB_MODE:
        from storage import seed
        seed()
    yield

app=FastAPI(title="Shramii Voice AI Agent",version="1.0",lifespan=lifespan)
app.mount("/static",StaticFiles(directory=ROOT/"dashboard"),name="static")

@app.get("/")
def home():return FileResponse(ROOT/"dashboard/index.html")

@app.get("/health")
def health():
    if DB_MODE:
        from storage import conn,MONGO
        from pymongo import MongoClient
        try:
            with conn() as c:c.execute("SELECT 1")
            with MongoClient(MONGO,serverSelectionTimeoutMS=2500) as m:m.admin.command("ping")
        except Exception:raise HTTPException(503,"Database unavailable")
    return {"status":"ok","mode":"database" if DB_MODE else "graph","simulation":True}

@app.get("/api/dashboard")
def dashboard():
    if DB_MODE:
        from storage import dashboard_snapshot
        return dashboard_snapshot()
    with lock:return {"visits":visits,"waiting":waiting,"calls":calls,"pending_outbox":None,"mode":"graph"}

@app.get("/api/faq")
def faq(q:str):return retrieve(q)

@app.get("/api/prompts")
def prompts():return REPLIES

class VoiceInput(BaseModel):
    language:Literal["hi","te"]
    text:str=Field(min_length=1,max_length=1800)

@app.post("/api/voice")
async def voice(req:VoiceInput):
    if not approved_text(req.language,req.text):
        raise HTTPException(422,"Only predefined assistant prompts may be spoken")
    try:
        audio=await synthesize(req.language,req.text)
    except Exception:
        raise HTTPException(503,"Online female voice unavailable. Check internet access and retry.")
    return Response(content=audio,media_type="audio/mpeg",headers={"Cache-Control":"private, max-age=3600"})

@app.get("/api/evaluate")
def evaluate():return evaluate_cases()

@app.get("/api/scenarios")
def scenarios():
    return [{"visit_id":vid,"key":key,"text":txt,"no_answer":na} for vid,key,txt,na in SCENARIOS]

def simulate(req):
    """Graph-only preview with no persistent bookings. Real allocations use storage.run_call."""
    with lock:
        v=next((v for v in visits if v["id"]==req.visit_id),None)
        if not v:raise ValueError("Unknown visit")
        payload=req.model_dump()
        previous=next((x for x in calls if x["request_id"]==req.request_id),None)
        if previous:
            if previous["input"]!=payload:raise ValueError("Request ID conflicts with a different request")
            return {**previous["result"],"replay":True}
        if v["do_not_call"]:raise ValueError("Customer has opted out; do not contact")
        if v["status"]=="cancelled":raise ValueError("Cancelled visit")
        avail=[s for s in SLOTS if sum(x["slot"]==s and x["technician_id"] is not None for x in visits)<3]
        r=GRAPH.invoke({**payload,"current_slot":v["slot"],"available_slots":avail},config={"run_name":"RepairVisitWorkflow","metadata":{"synthetic":True,"visit_id":v["id"]}})
        old=v["slot"];released=None
        disp=r["disposition"]
        if disp=="cancelled":
            released=old;v.update(slot=None,technician_id=None)
        elif disp=="rescheduled":
            target=r["details"]["preferred_slot"]
            tech=next(t for t in ("T1","T2","T3") if not any(x["technician_id"]==t and x["slot"]==target for x in visits))
            released=old;v.update(slot=target,technician_id=tech)
        v.update(status=disp,do_not_call=r.get("do_not_call",False),dispatchable=disp in ("confirmed","rescheduled"))
        if released:
            w=next((w for w in waiting if w["preferred_slot"]==released and not w["allocated_visit_id"] and w["opted_in"]),None)
            if w:
                tech=next(t for t in ("T1","T2","T3") if not any(x["technician_id"]==t and x["slot"]==released for x in visits))
                wid="W"+w["customer_id"];w["allocated_visit_id"]=wid
                visits.append({"id":wid,"customer_id":w["customer_id"],"name":w["name"],"status":"waitlist_confirmed","do_not_call":False,"technician_id":tech,"slot":released,"dispatchable":True})
                r["waitlist_allocation"]={"visit_id":wid,"technician_id":tech,"slot":released,"reason":"Highest-priority pre-consented waiting customer."}
        calls.append({"request_id":req.request_id,"visit_id":req.visit_id,"input":payload,"call_response":r["call_response"],"disposition":disp,"reason":r["reason"],"result":r})
        return r

@app.post("/api/call")
def call(req:CallInput):
    try:
        if DB_MODE:
            from storage import run_call
            return run_call(req.visit_id,req.key,req.text,req.request_id,req.no_answer,req.response_language,req.invalid_attempt)
        return simulate(req)
    except ValueError as e:raise HTTPException(409,str(e))
    except Exception:raise HTTPException(503,"Call processing unavailable. Retry using the same request ID.")

@app.post("/api/outbox/retry")
def retry_outbox():
    if not DB_MODE:raise HTTPException(409,"PostgreSQL/MongoDB mode required")
    from storage import flush_outbox
    return {"delivered":flush_outbox()}
