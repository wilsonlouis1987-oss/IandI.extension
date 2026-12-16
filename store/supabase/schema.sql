-- I&I BIM Tools store: licence storage. Run once in Supabase: SQL Editor -> New query -> paste -> Run.
-- One row per record: licences (lic/<key>), trials (trial/<computer id>), payments (pay/<payment id>)
-- and payments that need follow-up (problem/<id>). The store's server reads and writes it with the secret key.

create table if not exists public.iilicence_records (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);

-- Lock the table: row level security on and no policies, so the public (anon) key and signed-in users get nothing.
-- The server's secret / service_role key bypasses row level security.
alter table public.iilicence_records enable row level security;
revoke all on table public.iilicence_records from anon, authenticated;
