-- I&I BIM Tools store: licence storage and website enquiries. Run in Supabase: SQL Editor -> New query -> paste -> Run.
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

-- Website enquiries: one row per enquiry sent from the form on i-and-i-bim.com (newest last).
-- See them in Supabase: Table Editor -> enquiries. The store's server adds rows with the secret key.
create table if not exists public.enquiries (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  name text not null,
  contact text not null,
  company text,
  service text,
  project text,
  message text not null,
  page text
);

-- Same lock as above: nobody but the store's server can read or add enquiries.
alter table public.enquiries enable row level security;
revoke all on table public.enquiries from anon, authenticated;
