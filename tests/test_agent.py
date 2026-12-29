import pytest
from agent import GRAPH, retrieve, local_details

BASE={"visit_id":"V01","current_slot":"09:00-11:00","available_slots":["16:00-18:00"]}
def run(key,text="",**extra):
    return GRAPH.invoke({**BASE,"key":key,"text":text,**extra})
@pytest.mark.parametrize("key,text,extra,expected",[
 ("7","",{},"human"),("", "",{"no_answer":True},"human"),
 ("1","Actually, I will not be home",{},"human"),
 ("1","Come sometime after lunch, maybe",{},"human"),
 ("3","Problem: washer not spinning; Landmark: City Hall; 11:00-13:00",{},"human"),
 ("1","Reports a burning smell from appliance",{},"urgent"),
 ("1","How much will the repair cost?",{},"human"),
 ("1","Do not call me again",{},"opt_out"),
])
def test_recruiter_cases(key,text,extra,expected):
    s=run(key,text,**extra)
    assert s["disposition"]==expected and s["human"] and s["reason"]

def test_success_and_cancel():
    assert run("1","Problem: fridge not cooling; Landmark: school; 09:00-11:00")["disposition"]=="confirmed"
    assert run("2")["disposition"]=="cancelled"
    assert run("3","Problem: fridge not cooling; Landmark: school; 16:00-18:00")["disposition"]=="rescheduled"

def test_hindi_and_rag():
    d=local_details("समस्या: फ्रिज ठंडा नहीं है; लैंडमार्क: स्कूल; 09:00-11:00")
    assert d.language=="hi" and d.appliance_problem and d.address_landmark and d.preferred_slot=="09:00-11:00"
    assert retrieve("What is the inspection charge?")["sources"]==["F02"]
    assert retrieve("How much will the repair cost?")["found"] is False

def test_opt_out_overrides_cancel():
    s=run("2","Do not call me again")
    assert s["do_not_call"] and s["disposition"]=="opt_out"

def test_training_samples_match_schema():
    import json
    from pathlib import Path
    from agent import Details
    examples=[json.loads(line) for line in (Path(__file__).parent.parent/"data/training.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(examples)==10
    for ex in examples:
        expected=Details.model_validate(ex["output"]).model_dump()
        assert local_details(ex["input"]).model_dump()==expected


def test_provider_failure_and_invented_details_fall_back(monkeypatch):
    from langchain_core.runnables import RunnableLambda
    from agent import Details
    monkeypatch.setenv("GROQ_API_KEY","mock-key-not-a-real-secret")
    class Unavailable:
        def __init__(self,**kwargs):pass
        def with_structured_output(self,*a,**kw):
            def fail(_):raise TimeoutError("mock provider timeout")
            return RunnableLambda(fail)
    monkeypatch.setattr("agent.ChatGroq",Unavailable)
    result=run("1","Problem: fridge not cooling; Landmark: school; 09:00-11:00")
    assert result["disposition"]=="confirmed" and result["model_source"]=="local_provider_failure"
    class Invents(Unavailable):
        def with_structured_output(self,*a,**kw):
            return RunnableLambda(lambda _:Details(appliance_problem="washer destroyed",address_landmark="Grand Hotel",preferred_slot="09:00-11:00"))
    monkeypatch.setattr("agent.ChatGroq",Invents)
    result=run("1","09:00-11:00")
    assert result["human"] and result["model_source"]=="local_provider_failure"


def test_provider_cannot_override_exact_slot(monkeypatch):
    from langchain_core.runnables import RunnableLambda
    from agent import Details
    monkeypatch.setenv("GROQ_API_KEY","mock-key-not-a-real-secret")
    class Model:
        def __init__(self,**kwargs):pass
        def with_structured_output(self,*a,**kw):
            return RunnableLambda(lambda _:Details(appliance_problem="fridge not cooling",address_landmark="school",preferred_slot="16:00-18:00"))
    monkeypatch.setattr("agent.ChatGroq",Model)
    result=run("1","Problem: fridge not cooling; Landmark: school; 09:00-11:00")
    assert result["disposition"]=="confirmed" and result["model_source"]=="groq"
    assert result["details"]["preferred_slot"]=="09:00-11:00"
