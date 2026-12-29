"""Simulated telephone keypad and text input: no real calls or personal information."""
import argparse,json
from agent import GRAPH
from pathlib import Path
from agent import SLOTS
CASE_SPECS=json.loads((Path(__file__).parent/"data/scenarios.json").read_text(encoding="utf-8"))
SCENARIOS=[(row["visit_id"],row["key"],row["text"],row["no_answer"]) for row in CASE_SPECS]

def evaluate_cases():
    """Read-only deterministic review on the original ten-visit fixture, no model calls."""
    rows=[]
    for case in CASE_SPECS:
        input_data={k:case[k] for k in ("visit_id","key","text","no_answer")}
        current=SLOTS[(int(case["visit_id"][1:])-1)%4]
        r=GRAPH.invoke({**input_data,"current_slot":current,"available_slots":["14:00-16:00","16:00-18:00"],"local_only":True})
        passed=r["disposition"]==case["expected_disposition"] and r["customer_response"]["code"]==case["expected_code"]
        rows.append({**case,"passed":passed,"result":{k:r.get(k) for k in ("call_response","details","disposition","human","reason","customer_response","rag","model_source")}})
    return {"passed":sum(row["passed"] for row in rows),"total":len(rows),"cases":rows,"mode":"isolated_graph"}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--db",action="store_true",help="Use actual PostgreSQL and MongoDB instead of graph-only mode")
    args=parser.parse_args()
    if args.db:
        from storage import seed,run_call,schedule,human_cases,flush_outbox
        seed()
    for vid,key,txt,no_answer in SCENARIOS:
        if args.db:
            r=run_call(vid,key,txt,"demo-"+vid,no_answer)
        else:
            current=("09:00-11:00","11:00-13:00","14:00-16:00","16:00-18:00")[(int(vid[1:])-1)%4]
            r=GRAPH.invoke({"visit_id":vid,"key":key,"text":txt,"no_answer":no_answer,"current_slot":current,"available_slots":["16:00-18:00"]},config={"run_name":"RepairVisitWorkflow","metadata":{"synthetic":True,"visit_id":vid}})
        print(json.dumps({k:r.get(k) for k in ["visit_id","call_response","disposition","human","reason","details","waitlist_allocation","rag"]},ensure_ascii=False))
    if args.db:
        flush_outbox()
        print("Tomorrow's schedule:",json.dumps(schedule(),default=str))
        print("Mongo human queue:",json.dumps(human_cases(),default=str))
if __name__=="__main__":main()
