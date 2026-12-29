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

## Architecture

LangGraph state routes keypad responses to the detail extractor, then a decision agent, then human handoff if needed. A LangChain document retriever answers only authored FAQ/price-list facts. An optional Groq model uses a strict Pydantic schema, while the requested exact time window is validated deterministically. No model can directly commit a booking.

PostgreSQL is authoritative for customers, technicians, waiting list, visits, responses and exact slot reservations. A unique constraint enforces one technician per date/time window. Advisory transactions serialize changes and recheck availability. Duplicate request IDs replay the same decision or reject mismatched payloads. MongoDB stores variable-length transcripts, extracted JSON and decision logs. A PostgreSQL transactional outbox retries delivery through idempotent Mongo upserts.

Unconfirmed, urgent, ambiguous and opt-out visits remain non-dispatchable until human review; only explicit cancellations or successful reschedules release slots. Waiting list customers are synthetic, pre-consented for exact windows. No live telephony, no real personal data or real payment.

See `schema.sql` and `storage.py` for query and persistence. Full DB execution and live LangSmith trace sharing remain to be verified on a machine with the dependencies/services/credentials.
