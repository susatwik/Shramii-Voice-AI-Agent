"""Actual evidence from a completed ten-call database batch."""
import json
from storage import dashboard_snapshot,schedule,human_cases,conn,MONGO
from pymongo import MongoClient
s=dashboard_snapshot();schedule_rows=schedule();human=human_cases()
with conn() as c:
    duplicate=c.execute("SELECT count(*) AS n FROM (SELECT technician_id,service_date,slot FROM schedule GROUP BY 1,2,3 HAVING count(*)>1) d").fetchone()["n"]
with MongoClient(MONGO) as m:
    sample=m.repair.transcripts.find_one({"visit_id":"V10"})
    count=m.repair.transcripts.count_documents({})
assert len(s["calls"])==10 and len(human)==8 and count==10 and duplicate==0 and s["pending_outbox"]==0
assert sum(bool(v["dispatchable"]) for v in s["visits"])==2
assert sum(bool(w["allocated_visit_id"]) for w in s["waiting"])==1
print("PASS: 10 call responses; 8 human handoffs; 2 dispatchable; 1 waitlist allocation; 0 duplicate technician slots; 10 Mongo transcripts.")
print("POSTGRES schedule by technician:",json.dumps(schedule_rows,default=str))
print("MONGODB human cases:",json.dumps(human,default=str))
print("MONGODB sample transcript:",json.dumps(sample,ensure_ascii=False,default=str))
