"""Two bounded authenticated calls, including the full DB path when requested."""
import argparse,json,os,time
from pathlib import Path
from agent import GRAPH

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",action="store_true")
    args=p.parse_args()
    if not os.environ.get("GROQ_API_KEY"):
        print("SKIP: GROQ_API_KEY missing; no authenticated model call.")
        return
    samples=[
        ("V01","Problem: fridge not cooling; Landmark: school; 09:00-11:00","09:00-11:00","en"),
        ("V03","समस्या: फ्रिज ठंडा नहीं है; लैंडमार्क: स्कूल; 14:00-16:00","14:00-16:00","hi"),
    ]
    if args.db:
        from storage import run_call,conn,MONGO
        from pymongo import MongoClient
    rows=[]
    for vid,text,slot,lang in samples:
        t=time.perf_counter()
        rid="live-groq-"+vid
        if args.db:
            result=run_call(vid,"1",text,rid)
        else:
            result=GRAPH.invoke({"visit_id":vid,"key":"1","text":text,"current_slot":slot,"available_slots":[]})
        latency=round((time.perf_counter()-t)*1000)
        details=result.get("details",{})
        assert result.get("model_source")=="groq","Authenticated provider did not return validated output"
        assert result["disposition"]=="confirmed" and not result["human"]
        assert details.get("preferred_slot")==slot and details.get("language")==lang
        assert details.get("appliance_problem") and details.get("address_landmark")
        persisted=False
        if args.db:
            with conn() as c:
                saved=c.execute("SELECT result FROM call_responses WHERE request_id=%s",(rid,)).fetchone()
                assert saved["result"]["model_source"]=="groq"
                assert saved["result"]["details"]==details
            with MongoClient(MONGO,serverSelectionTimeoutMS=2500) as m:
                doc=m.repair.transcripts.find_one({"_id":rid})
                assert doc["model_source"]=="groq" and doc["extracted_json"]==details
            persisted=True
        row={"visit_id":vid,"source":"groq","latency_ms":latency,"details":details,"decision":result["disposition"],"postgres_and_mongo":persisted}
        rows.append(row);print(json.dumps(row,ensure_ascii=False))
    out=Path("output");out.mkdir(exist_ok=True)
    (out/"groq_live.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")

if __name__=="__main__":main()
