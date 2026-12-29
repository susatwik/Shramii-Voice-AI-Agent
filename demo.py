"""Simulated telephone keypad and text input: no real calls or personal information."""
import argparse,json
from agent import GRAPH
SCENARIOS=[
("V01","7","",False),("V02","","",True),("V03","1","Actually, I will not be home",False),
("V04","1","Come sometime after lunch, maybe",False),
("V05","3","Problem: washing machine not spinning; Landmark: City Hall; 11:00-13:00",False),
("V06","1","There is a burning smell from the appliance",False),
("V07","1","How much will the repair cost?",False),
("V08","1","Do not call me again",False),
("V09","2","",False),
("V10","1","Problem: fridge not cooling; Landmark: school; 11:00-13:00",False),
]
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
