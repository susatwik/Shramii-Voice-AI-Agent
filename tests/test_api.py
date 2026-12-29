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
