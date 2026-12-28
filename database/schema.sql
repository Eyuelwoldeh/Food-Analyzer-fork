-- Run once in Supabase: SQL Editor > New query > paste > Run. Safe to run again.

create table if not exists public.subscribers (
  user_id uuid primary key references auth.users (id) on delete cascade,
  email text not null,
  stripe_customer_id text unique,
  status text not null default 'none',  -- Stripe's subscription status
  -- past_due keeps access while Stripe retries a failed payment.
  has_access boolean not null
    generated always as (status in ('trialing', 'active', 'past_due')) stored,
  trial_used boolean not null default false,
  access_ends_at timestamptz,
  cancelling boolean not null default false,
  checks_today integer not null default 0,
  checks_date date not null default current_date,
  created_at timestamptz not null default now()
);

-- Only our server, which uses the secret key, may touch this table.
alter table public.subscribers enable row level security;
revoke all on public.subscribers from anon, authenticated;
grant select, insert, update on public.subscribers to service_role;

-- Count one meal check. Returns 'ok', 'limit' or 'no_access'.
-- Checking and counting in one statement stops quick taps passing the limit.
create or replace function public.use_check(p_user_id uuid, p_limit integer)
returns text language plpgsql set search_path = '' as $$
begin
  update public.subscribers
  set checks_today = case when checks_date = current_date then checks_today + 1 else 1 end,
      checks_date = current_date
  where user_id = p_user_id and has_access
    and (checks_date <> current_date or checks_today < p_limit);
  if found then
    return 'ok';
  end if;
  if exists (select 1 from public.subscribers where user_id = p_user_id and has_access) then
    return 'limit';
  end if;
  return 'no_access';
end $$;

revoke all on function public.use_check(uuid, integer) from public, anon, authenticated;
grant execute on function public.use_check(uuid, integer) to service_role;
