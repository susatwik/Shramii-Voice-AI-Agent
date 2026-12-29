"""PostgreSQL authority for reservations; MongoDB receives transcript events via an outbox."""
import hashlib,json,os
from datetime import date,timedelta
from pathlib import Path
from psycopg import connect
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pymongo import MongoClient
from agent import GRAPH,SLOTS
from responses import REPLIES,response_for

DB=os.getenv("DATABASE_URL","postgresql://repair:repair@localhost:5432/repair")
MONGO=os.getenv("MONGODB_URL","mongodb://localhost:27017")
def conn():
    return connect(DB,row_factory=dict_row)

def seed(day=None):
    day=day or date.today()+timedelta(days=1)
    with conn() as c:
        c.execute((Path(__file__).parent/"schema.sql").read_text(encoding="utf-8"))
        with c.cursor() as cur:
            cur.executemany("INSERT INTO customers(id,name) VALUES(%s,%s) ON CONFLICT DO NOTHING",[(f"C{i:02}",f"Mock customer {i}") for i in range(1,15)])
            cur.executemany("INSERT INTO technicians VALUES(%s,%s) ON CONFLICT DO NOTHING",[(f"T{i}",f"Technician {i}") for i in range(1,4)])
            for i in range(1,11):
                v=f"V{i:02}"
                cur.execute("INSERT INTO visits VALUES(%s,%s,%s,'reserved') ON CONFLICT DO NOTHING",(v,f"C{i:02}",day))
                if cur.rowcount:
                    cur.execute("INSERT INTO schedule VALUES(%s,%s,%s,%s,false)",(v,f"T{(i-1)//4+1}",day,SLOTS[(i-1)%4]))
            for i in range(11,15):
                cur.execute("INSERT INTO waiting_list(customer_id,priority,service_date,preferred_slot,opted_in) VALUES(%s,%s,%s,%s,true) ON CONFLICT DO NOTHING",(f"C{i:02}",i-10,day,SLOTS[(i-11)%4]))

def free(c,day,slot):
    return c.execute("""SELECT t.id FROM technicians t WHERE NOT EXISTS
        (SELECT 1 FROM schedule s WHERE s.technician_id=t.id AND s.service_date=%s AND s.slot=%s)
        ORDER BY t.id LIMIT 1""",(day,slot)).fetchone()

def fill_released(c,day,slot):
    """Only mock waitlist customers who explicitly pre-opted in to this exact slot."""
    tech=free(c,day,slot)
    if not tech:return None
    row=c.execute("""SELECT w.* FROM waiting_list w JOIN customers u ON u.id=w.customer_id
     WHERE w.service_date=%s AND w.preferred_slot=%s AND w.opted_in AND NOT u.do_not_call
       AND w.allocated_visit_id IS NULL ORDER BY w.priority LIMIT 1 FOR UPDATE OF w""",(day,slot)).fetchone()
    if not row:return None
    vid="W"+row["customer_id"]
    c.execute("INSERT INTO visits VALUES(%s,%s,%s,'waitlist_confirmed')",(vid,row["customer_id"],day))
    c.execute("INSERT INTO schedule VALUES(%s,%s,%s,%s,true)",(vid,tech["id"],day,slot))
    c.execute("UPDATE waiting_list SET allocated_visit_id=%s WHERE customer_id=%s",(vid,row["customer_id"]))
    return {"visit_id":vid,"technician_id":tech["id"],"slot":slot,"reason":"Highest-priority pre-consented waiting customer for released time window."}

def run_call(visit_id,key,text,request_id,no_answer=False,response_language="en",invalid_attempt=1):
    if not request_id or len(request_id)>128: raise ValueError("Valid request ID required")
    normalized={"visit_id":visit_id,"key":str(key),"text":text,"no_answer":bool(no_answer)}
    if response_language not in REPLIES: raise ValueError("Unsupported language")
    # Preserve previous default-English request digests.
    if response_language!="en": normalized["response_language"]=response_language
    if invalid_attempt not in (1,2,3): raise ValueError("Invalid attempt count")
    if invalid_attempt!=1: normalized["invalid_attempt"]=invalid_attempt
    digest=hashlib.sha256(json.dumps(normalized,sort_keys=True).encode()).hexdigest()
    # Stage 1: retrieve snapshot and run the potentially slow model outside the DB transaction.
    with conn() as c:
        replay=c.execute("SELECT request_hash,result FROM call_responses WHERE request_id=%s",(request_id,)).fetchone()
        if replay:
            if replay["request_hash"]!=digest: raise ValueError("Request ID conflicts with a different request")
            result=replay["result"]; result["replay"]=True
            return result
        v=c.execute("""SELECT v.*,s.slot,s.technician_id,u.do_not_call FROM visits v
            JOIN customers u ON u.id=v.customer_id LEFT JOIN schedule s ON s.visit_id=v.id WHERE v.id=%s""",(visit_id,)).fetchone()
        if not v:raise ValueError("Unknown visit")
        if v["do_not_call"]:raise ValueError("Customer has opted out; do not contact")
        if not v["slot"]:raise ValueError("Visit has no active reservation")
        avail=[slot for slot in SLOTS if free(c,v["service_date"],slot)]
    result=GRAPH.invoke({**normalized,"current_slot":v["slot"],"available_slots":avail},config={"run_name":"RepairVisitWorkflow","metadata":{"visit_id":visit_id,"synthetic":True}})
    with conn() as c:
        # Schedule-wide lock by service date, and a separate request lock to serialize replay.
        c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",("request:"+request_id,))
        c.execute("SELECT pg_advisory_xact_lock(hashtext(%s))",("schedule:"+str(v["service_date"]),))
        prior=c.execute("SELECT request_hash,result FROM call_responses WHERE request_id=%s",(request_id,)).fetchone()
        if prior:
            if prior["request_hash"]!=digest:raise ValueError("Request ID conflicts with a different request")
            result=prior["result"];result["replay"]=True;return result
        latest=c.execute("""SELECT v.status,s.slot,u.do_not_call FROM visits v JOIN customers u ON u.id=v.customer_id
         LEFT JOIN schedule s ON v.id=s.visit_id WHERE v.id=%s""",(visit_id,)).fetchone()
        disp=result["disposition"]
        if latest["do_not_call"]:
            raise ValueError("Customer has opted out; do not contact")
        if latest["slot"]!=v["slot"] or latest["status"]!=v["status"]:
            raise ValueError("Visit changed while processing; refresh before retrying")
        released=None
        if disp=="rescheduled":
            target=result["details"]["preferred_slot"]
            tech=free(c,v["service_date"],target)
            if not tech:
                result.update(disposition="human",human=True,reason_code="slot_full",reason="Requested slot became full before booking; human review required.",available_slots=[slot for slot in SLOTS if free(c,v["service_date"],slot)])
                result["customer_response"]=response_for(result)
                result["messages"][-1]=result["customer_response"]["text"]
                disp="human"
            else:
                c.execute("UPDATE schedule SET technician_id=%s,slot=%s,dispatchable=true WHERE visit_id=%s",(tech["id"],target,visit_id));released=v["slot"]
        if disp=="cancelled":
            c.execute("DELETE FROM schedule WHERE visit_id=%s",(visit_id,));released=v["slot"]
        elif disp=="confirmed":
            c.execute("UPDATE schedule SET dispatchable=true WHERE visit_id=%s",(visit_id,))
        elif disp in ("human","urgent","opt_out"):
            c.execute("UPDATE schedule SET dispatchable=false WHERE visit_id=%s",(visit_id,))
        if result.get("do_not_call"):
            c.execute("UPDATE customers SET do_not_call=true WHERE id=%s",(v["customer_id"],))
        c.execute("UPDATE visits SET status=%s WHERE id=%s",(disp,visit_id))
        if released:result["waitlist_allocation"]=fill_released(c,v["service_date"],released)
        document={"_id":request_id,"visit_id":visit_id,"transcript":[*result.get("messages",[]),text],"extracted_json":result.get("details"),"decision":disp,"reason":result["reason"],"human":result["human"],"model_source":result.get("model_source","local"),"rag":result.get("rag"),"customer_response":result.get("customer_response")}
        c.execute("INSERT INTO call_responses(request_id,request_hash,visit_id,call_response,disposition,reason,result) VALUES(%s,%s,%s,%s,%s,%s,%s)",(request_id,digest,visit_id,result["call_response"],disp,result["reason"],Jsonb(result)))
        c.execute("INSERT INTO mongo_outbox(request_id,document) VALUES(%s,%s)",(request_id,Jsonb(document)))
    flush_outbox()
    return result

def flush_outbox():
    """At-least-once outbox delivery; Mongo upsert by request ID prevents duplicate logs."""
    with conn() as c:
        rows=c.execute("SELECT request_id,document FROM mongo_outbox WHERE NOT delivered ORDER BY request_id LIMIT 100").fetchall()
        if not rows:return 0
        try:
            with MongoClient(MONGO,serverSelectionTimeoutMS=2500) as m:
                for r in rows:
                    m.repair.transcripts.replace_one({"_id":r["request_id"]},r["document"],upsert=True)
                    c.execute("UPDATE mongo_outbox SET delivered=true WHERE request_id=%s",(r["request_id"],))
        except Exception:
            # PostgreSQL commit already succeeded, so do not pretend the call failed. Retry later.
            return 0
        return len(rows)

def schedule():
    with conn() as c:
        return c.execute("""SELECT s.technician_id,s.slot,s.visit_id,v.customer_id,v.status,s.dispatchable
        FROM schedule s JOIN visits v ON v.id=s.visit_id WHERE s.service_date=current_date+1
        ORDER BY s.technician_id,s.slot""").fetchall()

def human_cases():
    with MongoClient(MONGO,serverSelectionTimeoutMS=2500) as m:
        return list(m.repair.transcripts.find({"human":True},{"_id":1,"visit_id":1,"decision":1,"reason":1}))

def dashboard_snapshot():
    """Explicitly separate held reservations from dispatchable appointments."""
    with conn() as c:
        visits=c.execute("""SELECT v.id,v.customer_id,u.name,v.status,u.do_not_call,s.technician_id,s.slot,s.dispatchable
            FROM visits v JOIN customers u ON u.id=v.customer_id LEFT JOIN schedule s ON s.visit_id=v.id
            WHERE v.service_date=current_date+1 ORDER BY v.id""").fetchall()
        waiting=c.execute("""SELECT w.*,u.name FROM waiting_list w JOIN customers u ON u.id=w.customer_id
            WHERE w.service_date=current_date+1 ORDER BY priority""").fetchall()
        calls=c.execute("SELECT request_id,visit_id,call_response,disposition,reason,result FROM call_responses ORDER BY created_at").fetchall()
        pending=c.execute("SELECT count(*) AS count FROM mongo_outbox WHERE NOT delivered").fetchone()["count"]
    return {"visits":visits,"waiting":waiting,"calls":calls,"pending_outbox":pending,"mode":"database"}
