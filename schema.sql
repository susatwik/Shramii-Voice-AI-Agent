CREATE TABLE IF NOT EXISTS customers(
  id text PRIMARY KEY, name text NOT NULL, do_not_call boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS technicians(id text PRIMARY KEY, name text NOT NULL);
CREATE TABLE IF NOT EXISTS visits(
  id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers(id),
  service_date date NOT NULL, status text NOT NULL CHECK(status IN
  ('reserved','confirmed','rescheduled','cancelled','human','urgent','opt_out','waitlist_confirmed'))
);
CREATE TABLE IF NOT EXISTS schedule(
  visit_id text PRIMARY KEY REFERENCES visits(id),
  technician_id text NOT NULL REFERENCES technicians(id),
  service_date date NOT NULL,
  slot text NOT NULL CHECK(slot IN ('09:00-11:00','11:00-13:00','14:00-16:00','16:00-18:00')),
  dispatchable boolean NOT NULL DEFAULT false,
  UNIQUE(technician_id,service_date,slot)
);
CREATE TABLE IF NOT EXISTS waiting_list(
  customer_id text PRIMARY KEY REFERENCES customers(id),
  priority integer NOT NULL UNIQUE,
  service_date date NOT NULL, preferred_slot text NOT NULL,
  opted_in boolean NOT NULL DEFAULT false,
  allocated_visit_id text UNIQUE REFERENCES visits(id)
);
CREATE TABLE IF NOT EXISTS call_responses(
  request_id text PRIMARY KEY, request_hash text NOT NULL, visit_id text NOT NULL REFERENCES visits(id),
  call_response text NOT NULL, disposition text NOT NULL, reason text NOT NULL,
  result jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS mongo_outbox(
  request_id text PRIMARY KEY REFERENCES call_responses(request_id),
  document jsonb NOT NULL, delivered boolean NOT NULL DEFAULT false
);
