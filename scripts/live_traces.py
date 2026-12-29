"""Real LangSmith successful/failed trace pair; only synthetic data is shared."""
import json,os,time,uuid
from pathlib import Path
from langsmith import Client,traceable,tracing_context
from langsmith.utils import LangSmithNotFoundError
from agent import GRAPH

def main():
    if not os.getenv("LANGSMITH_API_KEY"):
        print("SKIP: LANGSMITH_API_KEY missing; no trace links fabricated.")
        return
    client=Client(api_url=os.getenv("LANGSMITH_ENDPOINT") or None,
                  workspace_id=os.getenv("LANGSMITH_WORKSPACE_ID") or None,
                  timeout_ms=10000)
    # Fail before spending model credits if the token cannot read this workspace.
    try:
        next(iter(client.list_projects(limit=1)),None)
    except Exception as exc:
        raise SystemExit("LangSmith workspace preflight failed. Check endpoint, workspace ID and read/write key access ("+type(exc).__name__+").") from None
    project=os.getenv("LANGSMITH_PROJECT","shramii-voice-agent")
    @traceable(name="Validated synthetic repair visit",run_type="chain",client=client,project_name=project)
    def run(payload):
        result=GRAPH.invoke(payload)
        if result["human"]:
            raise ValueError("Synthetic validation failed: "+result["reason"])
        return result
    base={"visit_id":"VTRACE","key":"1","text":"Problem: fridge not cooling; Landmark: School; 09:00-11:00","current_slot":"09:00-11:00","available_slots":[]}
    good_id,bad_id=uuid.uuid4(),uuid.uuid4()
    with tracing_context(enabled=True,client=client,project_name=project):
        good=run(base,langsmith_extra={"run_id":good_id})
        assert good["disposition"]=="confirmed"
        if os.getenv("GROQ_API_KEY"):
            assert good.get("model_source")=="groq","The successful trace must contain actual model extraction"
        try:run({**base,"text":"Come sometime after lunch, maybe"},langsmith_extra={"run_id":bad_id})
        except ValueError:pass
        else:raise AssertionError("Expected failed synthetic validation")
    client.flush(timeout=15)
    report={}
    for name,run_id in [("successful",good_id),("failed",bad_id)]:
        for i in range(10):
            try:
                recorded=client.read_run(run_id,load_child_runs=True);break
            except LangSmithNotFoundError:
                if i==9:raise
                time.sleep(1)
        assert bool(recorded.error)==(name=="failed"),"Unexpected trace status"
        assert recorded.child_runs,"Missing child graph trace"
        # Only mock data. Sharing makes the trace accessible to anyone with the link.
        report[name]={"run_id":str(run_id),"url":client.share_run(run_id),"status":"error" if recorded.error else "success","child_runs":len(recorded.child_runs)}
    out=Path("output");out.mkdir(exist_ok=True)
    (out/"langsmith_traces.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))

if __name__=="__main__":main()
