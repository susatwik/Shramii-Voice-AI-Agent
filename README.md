# Shramii — Voice AI Agent (assessment prototype)

A text simulation of the appliance repair confirmation workflow. No real calls or customer data.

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

Configure environment variables privately using .env.example as a guide. Export GROQ_API_KEY to enable optional LangChain structured extraction; without it, the deterministic Hindi/English extractor stays available. Set LANGSMITH_TRACING=true, LANGSMITH_API_KEY and LANGSMITH_PROJECT to trace the actual graph runs. Do not commit secrets.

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

Run `python -m uvicorn api:app --host 127.0.0.1 --port 8000` for the graph-only preview. Open http://127.0.0.1:8000. For a durable database-backed session, start Docker Compose then set `SHRAMII_MODE=database` before running the same command. The dashboard supports an interactive simulated call, keypad (1, 2, 3, invalid key, no answer), English/Hindi polite prompts via browser speech synthesis, editable voice transcription where supported, an automated ten-call batch, technician schedule, waiting-list allocation, and human handoff. No real phone calls are made. Physical microphones, installed speech voices and network-based browser speech recognition vary by device; typing always works.

On a fresh database, the standard ten-call scenario produces eight handoffs, two dispatchable visits (one waitlist allocation), ten call records and ten MongoDB documents, with no duplicate technician slots. The verification script is `python -m scripts.verify_databases` after the batch.

## Assignment case results

The [initial full CI run](https://github.com/susatwik/Shramii-Voice-AI-Agent/actions/runs/52533647569) passed all 17 tests, including the real database and desktop/mobile browser checks. The case results below come from the tested synthetic batch.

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

Two additional cases verify explicit cancellation with waiting-list allocation and valid confirmation. The [10 JSONL examples](data/training.jsonl) are checked against the structured extraction schema. Real phone calls and physical microphone functionality are not required by the assignment and have not been tested.

## CI and LangSmith

GitHub Actions starts disposable PostgreSQL and MongoDB containers, runs the full test suite, executes Chromium against the database-backed dashboard, and verifies persisted data. Local graph-only tests skip the three database-only tests unless RUN_DB_TESTS=1. Do not run those tests against any database containing real data: the fixtures truncate the mock tables.

To enable real provider verification, add fresh `GROQ_API_KEY` and `LANGSMITH_API_KEY` as GitHub Actions repository secrets. The workflow omits live verification when absent rather than reporting fabricated success. With LangSmith configured, `python -m scripts.live_traces` uploads and verifies a successful graph run plus a deliberately failed synthetic validation trace. It creates shareable links containing mock data only; never use real customer details in this script. The live Groq check exercises two authenticated confirmations in English and Hindi and verifies the resulting PostgreSQL and MongoDB records. The deterministic regression and browser checks use no provider credentials. Record a new walkthrough only by manually dispatching the workflow with the `record_video` input enabled.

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
