"""Explicitly reset disposable mock services; never use with real customer data."""
import argparse
from storage import conn, seed, MONGO
from pymongo import MongoClient
p=argparse.ArgumentParser()
p.add_argument("--confirm-synthetic",action="store_true",required=True)
p.parse_args()
with conn() as c:
    c.execute("TRUNCATE mongo_outbox, call_responses, waiting_list, schedule, visits, technicians, customers CASCADE")
with MongoClient(MONGO) as m:m.repair.transcripts.delete_many({})
seed()
print("Synthetic demo reset: 10 visits, 3 technicians, 4 waiting customers.")
