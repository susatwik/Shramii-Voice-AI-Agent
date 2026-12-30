import copy
import pytest
from fastapi.testclient import TestClient
import api
from demo import SCENARIOS
@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api,"DB_MODE",False)
    monkeypatch.setattr(api,"visits",api.baseline())
    monkeypatch.setattr(api,"calls",[])
    waiting=copy.deepcopy(api.waiting)
    for w in waiting:w["allocated_visit_id"]=None
    monkeypatch.setattr(api,"waiting",waiting)
    with TestClient(api.app) as c:yield c

def test_batch_api_and_unique_schedule(client):
    assert client.get("/health").json()["mode"]=="graph"
    expected=["human","human","human","human","human","urgent","human","opt_out","cancelled","confirmed"]
    for (vid,k,t,n),disp in zip(SCENARIOS,expected):
        data={"visit_id":vid,"key":k,"text":t,"no_answer":n,"request_id":"test-"+vid}
        r=client.post("/api/call",json=data)
        assert r.status_code==200 and r.json()["disposition"]==disp
        replay=client.post("/api/call",json=data)
        assert replay.status_code==200 and replay.json()["replay"]
    s=client.get("/api/dashboard").json()
    assert len(s["calls"])==10
    assert len([w for w in s["waiting"] if w["allocated_visit_id"]])==1
    assert len([v for v in s["visits"] if v["dispatchable"]])==2
    occupied=[(v["technician_id"],v["slot"]) for v in s["visits"] if v["slot"]]
    assert len(set(occupied))==len(occupied)
    assert client.post("/api/call",json={"visit_id":"V08","key":"1","request_id":"new"}).status_code==409
    assert client.post("/api/call",json={"visit_id":"V01","key":"2","request_id":"test-V01"}).status_code==409

def test_faq_and_validation(client):
    assert client.get("/api/faq",params={"q":"inspection charge"}).json()["sources"]==["F02"]
    assert not client.get("/api/faq",params={"q":"cost of replacing motor?"}).json()["found"]
    assert client.post("/api/call",json={"visit_id":"bad","request_id":"x"}).status_code==422
    assert client.post("/api/call",json={"visit_id":"V99","request_id":"x","key":"1"}).status_code==409


def test_isolated_evaluation_and_localized_retry(client):
    report=client.get("/api/evaluate").json()
    assert report["passed"]==report["total"]==10
    assert len(client.get("/api/dashboard").json()["calls"])==0
    assert len(client.get("/api/prompts").json()["te"])>=10
    base={"visit_id":"V01","response_language":"te","text":""}
    bad=client.post("/api/call",json={**base,"key":"#","request_id":"invalid"}).json()
    assert bad["customer_response"]["code"]=="invalid_key" and bad["human"]
    assert bad["customer_response"]["language"]=="te"
    payload={**base,"key":"1","request_id":"valid","text":"సమస్య: ఫ్రిజ్ పనిచేయడం లేదు; ల్యాండ్‌మార్క్: స్కూల్; 09:00-11:00"}
    good=client.post("/api/call",json=payload).json()
    assert good["disposition"]=="confirmed" and good["details"]["language"]=="te"
    assert client.post("/api/call",json=payload).json()["replay"]
    assert client.post("/api/call",json={**payload,"response_language":"hi"}).status_code==409
    state=client.get("/api/dashboard").json()
    assert len(state["calls"])==2
    assert sum(v["dispatchable"] for v in state["visits"])==1


def test_third_invalid_attempt_records_final_handoff(client):
    for attempt,key in enumerate(("7","*","#"),1):
        r=client.post("/api/call",json={"visit_id":"V01","request_id":f"attempt-{attempt}","key":key,"invalid_attempt":attempt}).json()
        assert r["customer_response"]["code"]==("invalid_limit" if attempt==3 else "invalid_key")
        assert r["human"]
    state=client.get("/api/dashboard").json()
    assert len(state["calls"])==3 and not any(v["dispatchable"] for v in state["visits"])


@pytest.mark.parametrize("language,voice", [("hi","hi-IN-SwaraNeural"),("te","te-IN-ShrutiNeural")])
def test_online_female_voice(client,monkeypatch,language,voice):
    from voice import VOICES, approved_text
    assert VOICES[language]==voice
    text=api.REPLIES[language]["intro"]
    seen=[]
    async def fake(lang,prompt):
        seen.append((lang,prompt))
        return b"ID3-test-audio"
    monkeypatch.setattr(api,"synthesize",fake)
    response=client.post("/api/voice",json={"language":language,"text":text})
    assert response.status_code==200
    assert response.headers["content-type"]=="audio/mpeg"
    assert response.content==b"ID3-test-audio"
    assert seen==[(language,text)]
    assert approved_text(language,api.REPLIES[language]["slot_full"]+" [14:00-16:00 · 16:00-18:00]")
    assert client.post("/api/voice",json={"language":language,"text":"Private customer transcript"}).status_code==422
    assert len(seen)==1
    async def unavailable(*args):raise TimeoutError
    monkeypatch.setattr(api,"synthesize",unavailable)
    assert client.post("/api/voice",json={"language":language,"text":text}).status_code==503
    assert client.post("/api/voice",json={"language":"en","text":text}).status_code==422
