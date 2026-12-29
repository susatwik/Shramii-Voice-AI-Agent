"""Run only against disposable synthetic PostgreSQL + MongoDB containers."""
import os
import pytest
pytestmark=pytest.mark.skipif(os.getenv("RUN_DB_TESTS")!="1",reason="requires disposable PostgreSQL and MongoDB")
from demo import SCENARIOS

@pytest.fixture
def seeded():
    from storage import conn,seed,MONGO
    from pymongo import MongoClient
    seed()
    with conn() as c:c.execute("TRUNCATE mongo_outbox, call_responses, waiting_list, schedule, visits, technicians, customers CASCADE")
    with MongoClient(MONGO) as m:m.repair.transcripts.delete_many({})
    seed()
    yield
    with conn() as c:c.execute("TRUNCATE mongo_outbox, call_responses, waiting_list, schedule, visits, technicians, customers CASCADE")
    with MongoClient(MONGO) as m:m.repair.transcripts.delete_many({})

def test_real_database_full_flow(seeded):
    from storage import run_call,conn,dashboard_snapshot,human_cases,MONGO,flush_outbox
    from pymongo import MongoClient
    expected=["human","human","human","human","human","urgent","human","opt_out","cancelled","confirmed"]
    for (vid,key,txt,na),disp in zip(SCENARIOS,expected):
        r=run_call(vid,key,txt,"test-"+vid,na)
        assert r["disposition"]==disp
        assert run_call(vid,key,txt,"test-"+vid,na)["replay"]
    flush_outbox()
    s=dashboard_snapshot()
    assert len(s["calls"])==10 and s["pending_outbox"]==0
    assert sum(bool(x["allocated_visit_id"]) for x in s["waiting"])==1
    assert sum(bool(x["dispatchable"]) for x in s["visits"])==2
    assert len(human_cases())==8
    with MongoClient(MONGO) as m:
        assert m.repair.transcripts.count_documents({})==10
        d=m.repair.transcripts.find_one({"_id":"test-V10"})
        assert d["extracted_json"]["preferred_slot"]=="11:00-13:00"
    with conn() as c:
        assert c.execute("SELECT count(*) AS n FROM (SELECT technician_id,service_date,slot FROM schedule GROUP BY 1,2,3 HAVING count(*)>1) d").fetchone()["n"]==0
    with pytest.raises(ValueError,match="opted out"):run_call("V08","1","","new")
    with pytest.raises(ValueError,match="conflicts"):run_call("V01","2","","test-V01")

def test_concurrent_idempotency_and_outbox_recovery(seeded,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import storage
    from pymongo import MongoClient
    txt="Problem: fridge not cooling; Landmark: School; 09:00-11:00"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda _:storage.run_call("V01","1",txt,"same"),range(2)))
    assert sum(bool(r.get("replay")) for r in results)==1
    original=storage.MongoClient
    def fail(*args,**kwargs):raise RuntimeError("simulated Mongo unavailable")
    monkeypatch.setattr(storage,"MongoClient",fail)
    out=storage.run_call("V02","2","","outage")
    assert out["disposition"]=="cancelled" and storage.dashboard_snapshot()["pending_outbox"]==1
    monkeypatch.setattr(storage,"MongoClient",original)
    assert storage.flush_outbox()==1
    assert storage.dashboard_snapshot()["pending_outbox"]==0
    with MongoClient(storage.MONGO) as m:assert m.repair.transcripts.count_documents({"_id":"outage"})==1

def test_unique_constraint_rejects_same_technician_slot(seeded):
    from storage import conn
    from psycopg.errors import UniqueViolation
    with pytest.raises(UniqueViolation):
        with conn() as c:c.execute("UPDATE schedule SET technician_id='T1',slot='09:00-11:00' WHERE visit_id='V02'")


def test_localized_invalid_then_confirm_audit(seeded):
    from storage import run_call,dashboard_snapshot,MONGO
    from pymongo import MongoClient
    bad=run_call("V01","#","","invalid-te",response_language="te")
    assert bad["customer_response"]["code"]=="invalid_key" and bad["human"]
    txt="సమస్య: ఫ్రిజ్ పనిచేయడం లేదు; ల్యాండ్‌మార్క్: స్కూల్; 09:00-11:00"
    good=run_call("V01","1",txt,"confirmed-te",response_language="te")
    assert good["disposition"]=="confirmed" and good["details"]["language"]=="te"
    assert run_call("V01","1",txt,"confirmed-te",response_language="te")["replay"]
    with pytest.raises(ValueError,match="conflicts"):
        run_call("V01","1",txt,"confirmed-te",response_language="hi")
    state=dashboard_snapshot()
    assert len(state["calls"])==2 and sum(bool(v["dispatchable"]) for v in state["visits"])==1
    with MongoClient(MONGO) as m:
        docs=list(m.repair.transcripts.find({}))
        assert len(docs)==2 and all(d["customer_response"]["language"]=="te" for d in docs)
