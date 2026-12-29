import os,json,time
from agent import extract
if not os.environ.get("GROQ_API_KEY"):
    print("SKIP: GROQ_API_KEY missing; no authenticated model call.")
else:
    for text in ["Problem: fridge not cooling; Landmark: school; 09:00-11:00","समस्या: फ्रिज ठंडा नहीं है; लैंडमार्क: स्कूल; 09:00-11:00"]:
        t=time.perf_counter();details,source=extract(text)
        print(json.dumps({"source":source,"latency_ms":round((time.perf_counter()-t)*1000),"details":details.model_dump()},ensure_ascii=False))
        assert source=="groq","Authenticated provider did not return a validated result"
        assert details.preferred_slot=="09:00-11:00" and details.appliance_problem and details.address_landmark
