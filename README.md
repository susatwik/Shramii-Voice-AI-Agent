# Shramii — Voice AI Agent (assessment prototype)

A browser-based voice and text simulation of the appliance repair confirmation workflow. No real calls or customer data.

## Setup

Python 3.12. Install dependencies:
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python demo.py
```

For the full PostgreSQL + MongoDB demonstration:
```bash
docker compose up -d --wait
python demo.py --db
```

Configure environment variables privately using .env.example as a guide. Export GROQ_API_KEY to enable optional LangChain structured extraction; without it, the deterministic English/Hindi/Telugu extractor stays available. Set LANGSMITH_TRACING=true, LANGSMITH_API_KEY and LANGSMITH_PROJECT to trace the actual graph runs. Do not commit secrets.

### Windows (Command Prompt)

With Python 3.12 installed, from the repository folder:

```cmd
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn api:app --port 8000
```

Open http://localhost:8000. The multilingual FAQ and JSONL files are read explicitly as UTF-8, regardless of Windows' default code page. If running an older checkout, use `.venv\Scripts\python.exe -X utf8 -m uvicorn api:app --port 8000` or pull the latest code.

## Architecture

LangGraph state routes keypad responses to the detail extractor, then a decision agent, then human handoff if needed. A LangChain document retriever answers only authored FAQ/price-list facts. An optional Groq model uses a strict Pydantic schema, while the requested exact time window is validated deterministically. No model can directly commit a booking.

PostgreSQL is authoritative for customers, technicians, waiting list, visits, responses and exact slot reservations. A unique constraint enforces one technician per date/time window. Advisory transactions serialize changes and recheck availability. Duplicate request IDs replay the same decision or reject mismatched payloads. MongoDB stores variable-length transcripts, extracted JSON and decision logs. A PostgreSQL transactional outbox retries delivery through idempotent Mongo upserts.

Unconfirmed, urgent, ambiguous and opt-out visits remain non-dispatchable until human review; only explicit cancellations or successful reschedules release slots. Waiting list customers are synthetic, pre-consented for exact windows. No live telephony, no real personal data or real payment.

See [schema.sql](schema.sql) for the tables, [storage.py](storage.py) for the transactions, [flow.mmd](docs/flow.mmd) for the agent flow and [INTEGRATION.md](docs/INTEGRATION.md) for the one-page platform integration design.

**Tomorrow's schedule (PostgreSQL):**

```sql
SELECT s.technician_id, s.slot, s.visit_id, v.status, s.dispatchable
FROM schedule s JOIN visits v ON v.id = s.visit_id
WHERE s.service_date = CURRENT_DATE + 1
ORDER BY s.technician_id, s.slot;
```

**Human escalation records (MongoDB / mongosh):**

```javascript
db.getSiblingDB("repair").transcripts.find(
  { human: true },
  { visit_id: 1, decision: 1, reason: 1 }
)
```

## Free voice dashboard

Run `python -m uvicorn api:app --host 127.0.0.1 --port 8000` for the graph-only preview. Open http://127.0.0.1:8000. For a durable database-backed session, start Docker Compose then set `SHRAMII_MODE=database` before running the same command. The dashboard has a complete 12-key dial pad (0–9, * and #). Select a mock customer and start a simulated call. Keys 1 and 3 collect editable typed or spoken details; key 2 records a cancellation immediately. Every invalid key is recorded immediately, keeps the reservation non-dispatchable, and asks for a valid key. After three invalid attempts, the call ends in a human-review state. The separate No answer button records a missed call; it is not an invalid key. A corrected reply uses a new request ID; failed network requests are retried with the original payload and ID.

**English, Hindi and Telugu:** the language selector controls both the customer-facing response and speech recognition. The backend returns structured `customer_response` JSON (language, reason code, exact reply, missing fields, available alternatives, confirmed slot) alongside the original exact extraction and audit decision. The latest JSON is immediately visible and copyable. All 57 curated phrases live in [data/responses.json](data/responses.json) (19 per language); all five authored FAQ answers have Hindi and Telugu translations. The original ten required English/Hindi training samples remain in [data/training.jsonl](data/training.jsonl); five additional Telugu samples are in [data/training_telugu.jsonl](data/training_telugu.jsonl).

**Free female voice playback:** the browser uses only explicitly labelled female voices or recognized female voice names. It never switches to a male or unknown system default. On Windows try Microsoft Edge and select an available recognized voice such as Neerja or Zira (English), Swara or Kalpana (Hindi), or Shruti (Telugu). Voice availability depends on the voices exposed by the browser; Windows Settings → Time & language → Speech can help manage installed voices. Hindi and Telugu also offer Swara and Shruti respectively through the no-key online Edge TTS fallback (internet required). Only predefined assistant text and public demo time windows are sent to that service, never customer transcripts. If it is unavailable, Replay last prompt or an installed female voice can be used; text remains readable. Audio quality and physical microphone behavior require testing on the actual laptop. No paid TTS provider or real phone number is required.

**Run assignment checks** executes the ten original fixture cases without mutating any appointments or calling a paid model. Expand each case to inspect the actual output and expected disposition. The separate **Run 10 mock calls** action applies the cases to the live demo state, skipping visits already processed; restart the graph-only server to start fresh. No real calls are made.

On a fresh database, the standard ten-call scenario produces eight handoffs, two dispatchable visits (one waitlist allocation), ten call records and ten MongoDB documents, with no duplicate technician slots. The verification script is `python -m scripts.verify_databases` after the batch.

## Assignment case results

The [initial full CI run](https://github.com/susatwik/Shramii-Voice-AI-Agent/actions/runs/52533647569) passed all 17 tests, including the real database and desktop/mobile browser checks. The case results below come from the tested synthetic batch; [complete current graph results](docs/test_case_results.json) contain the actual JSON replies for every case. The dashboard's isolated suite executes these checks again on demand.

| Case | Observed disposition | Reason |
|---|---|---|
| 7 pressed | Human | No valid confirmation; hold reservation |
| No answer | Human | No explicit confirmation; hold reservation |
| Confirms then says not home | Human | Contradictory answer |
| Sometime after lunch | Human | Exact time missing |
| Requests full slot | Human | Original reservation retained |
| Burning smell | Urgent | Safety escalation; no dispatch authorized |
| Unknown repair price | Human | No grounded FAQ answer |
| Do not call again | Opt-out | Record preference; prevent further calls |

Two additional cases verify explicit cancellation with waiting-list allocation and valid confirmation. The [10 JSONL examples](data/training.jsonl) are checked against the structured extraction schema. The assignment accepts a simulation. Real phone calls and physical microphone functionality have not been tested.

## CI and LangSmith

GitHub Actions starts disposable PostgreSQL and MongoDB containers, runs the full test suite, executes Chromium against the database-backed dashboard, and verifies persisted data. Local graph-only tests skip the three database-only tests unless RUN_DB_TESTS=1. Do not run those tests against any database containing real data: the fixtures truncate the mock tables.

To enable real provider verification, add fresh `GROQ_API_KEY` and `LANGSMITH_API_KEY` as GitHub Actions repository secrets. To avoid unnecessary provider usage, the workflow runs authenticated checks only when manually dispatched with `verify_live` enabled; missing credentials are explicitly skipped. The standard push CI still exercises both real databases and the browser. With LangSmith configured, `python -m scripts.live_traces` uploads and verifies a successful graph run plus a deliberately failed synthetic validation trace. It creates shareable links containing mock data only; never use real customer details in this script. The live Groq check exercises two authenticated confirmations in English and Hindi and verifies the resulting PostgreSQL and MongoDB records. The deterministic regression and browser checks use no provider credentials. Record a new walkthrough only by manually dispatching the workflow with the `record_video` input enabled.

### LangSmith workspace configuration

If the provider returns HTTP 403, check the API key's workspace read/write access and whether the workspace is in the correct region. Set repository Actions variables `LANGSMITH_WORKSPACE_ID` (workspace UUID) and `LANGSMITH_ENDPOINT` (region-specific API URL), or export these locally. The trace script checks workspace access before a model call, and retries only when an uploaded trace is not yet visible.

### Authenticated verification evidence

[CI run 52538951365](https://github.com/susatwik/Shramii-Voice-AI-Agent/actions/runs/52538951365) completed successfully on code commit `4a26ef0`. All 19 tests passed (zero failures/skips), container startup and desktop/mobile browser checks passed, and the ten-call batch verified 10 PostgreSQL call responses, 10 MongoDB transcripts, eight handoffs, two dispatchable visits, one waitlist allocation and zero double-booked slots.

Two authenticated Groq confirmations persisted in both databases: English 295 ms and Hindi 187 ms. The earlier HTTP 403 was resolved by using a personal access token and the AWS US region endpoint (`https://aws.api.smith.langchain.com`); the key lives only in an encrypted repository secret.

| LangSmith trace | Verified outcome |
|---|---|
| [Successful confirmation](https://aws.smith.langchain.com/public/eef9115f-538f-4ff9-969f-54ed3037115b/r) | Validated model extraction and confirmed appointment |
| [Failed validation](https://aws.smith.langchain.com/public/597bee35-737b-4e83-9977-9e1892fcd8aa/r) | Deliberate ambiguous-time failure; human review, no dispatch |

Both traces were read back through the authenticated SDK, include the graph child run and were shared through LangSmith. They contain synthetic data only. Download the **Shramii-verification** artifact from the CI run for the regression, database and browser evidence as well as the trace JSON. No new video was recorded during the final verification.
