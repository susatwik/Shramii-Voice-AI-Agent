# One-page integration design (proposed, not a deployed API)

```mermaid
flowchart LR
  B[Booking platform] -->|POST visits/confirm| Q[Call job queue]
  Q --> T[Telephony provider or simulator]
  T -->|Signed keypad/transcript webhook| A[LangGraph agents]
  A -->|Atomic reservation transaction| P[(PostgreSQL)]
  A -->|Human escalation| H[Coordinator queue]
  P -->|Transactional outbox| M[(MongoDB)]
  P -->|Schedule / status API| B
  A --> L[LangSmith trace]
```

**Proposed endpoints**: POST /confirmation-jobs schedules an authorized call; POST /telephony/events accepts signed, idempotent provider events; GET /visits/{id} returns status; GET /schedule?date= returns dispatchable and held slots; POST /handoffs/{id}/resolve requires an authorized human coordinator.

**PostgreSQL** owns customers, visits, technicians, waiting list, schedule, call responses, and outbox. The unique technician/date/slot constraint rejects double booking even if multiple workers attempt the same reservation.

**MongoDB** stores one variable-length transcript and structured extraction per call ID, plus decision/reason, handoff and retrieval evidence. The outbox supplies retryable delivery, rather than coupling Mongo availability to scheduling.

**Failures**: authenticate/sign webhooks, validate event order and idempotency keys, retry no-answer only within opt-in contact policy, never call opted-out customers, route uncertain cases to a human, never guess repair prices, and retry outbox failures safely. If a slot fills while the agent is processing, recheck inside the write transaction and retain the original booking for manual review. In production, redact personal details from traces and enforce retention and access restrictions.

**Limitations**: mock data only, no live phone calls or actual booking platform integration. This document describes integration boundaries; the repository demonstrates the prototype graph and persistence.
