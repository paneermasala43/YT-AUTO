-- Run once in Supabase SQL editor. Private bucket: originals. Do not make it public.
create table if not exists public.settings (id int primary key check(id=1), data jsonb not null default '{}');
insert into public.settings(id,data) values (1,'{"enabled":false,"daily":3,"times":["09:00","14:00","20:00"],"timezone":"Asia/Kolkata","lead_minutes":120,"canva":false,"monthly_jobs":100,"channel":"","made_for_kids":null,"synthetic":null,"order":"oldest"}') on conflict do nothing;
create table if not exists public.sources (id text primary key, platform text not null, title text not null default '', url text not null, published_at timestamptz, media_id text, object_path text, rights boolean not null default false, created_at timestamptz default now());
create table if not exists public.jobs (id bigint generated always as identity primary key, source_id text not null unique references public.sources(id), publish_at timestamptz not null, status text not null default 'queued', stage text not null default 'calendar', attempts int not null default 0, retry_at timestamptz not null default now(), updated_at timestamptz not null default now(), youtube_id text unique, target_channel text, upload_session text, upload_size bigint, title text, description text, error text, history jsonb not null default '[]');
alter table public.jobs add column if not exists target_channel text;
create index if not exists jobs_due on public.jobs(status,publish_at,retry_at);
create table if not exists public.credentials (id text primary key, value text not null);
alter table public.settings enable row level security;
alter table public.sources enable row level security;
alter table public.jobs enable row level security;
alter table public.credentials enable row level security;
revoke all on public.settings, public.sources, public.jobs, public.credentials from anon, authenticated;
insert into storage.buckets(id,name,public) values ('originals','originals',false) on conflict do nothing;
-- Atomic claim; only one expensive job at a time. No auto replay of ambiguous uploads.
create or replace function public.claim_job(lead int, cap int, force_day text default null, tz text default 'Asia/Kolkata') returns setof public.jobs language plpgsql security invoker set search_path=public as $$
begin
 perform pg_advisory_xact_lock(771234);
 if exists(select 1 from jobs where status='running') then return; end if;
 if (select coalesce(sum(attempts),0) from jobs where updated_at >= date_trunc('month',now())) >= cap then return; end if;
 return query update jobs j set status='running',stage='audio',attempts=j.attempts+1,updated_at=now(),error=null
 where j.id=(select k.id from jobs k join sources s on s.id=k.source_id where k.status in ('queued','retry') and k.attempts<3 and k.retry_at<=now() and s.rights and (s.object_path is not null or (s.platform='instagram' and s.media_id is not null)) and k.publish_at>now()+interval '5 minutes' and ((force_day is null and k.publish_at<=now()+make_interval(mins=>lead)) or (force_day is not null and (k.publish_at at time zone tz)::date::text=force_day)) order by k.publish_at limit 1 for update of k skip locked) returning j.*;
end;$$;
revoke all on function public.claim_job(int,int,text,text) from public, anon, authenticated;
grant execute on function public.claim_job(int,int,text,text) to service_role;
-- Newer Supabase projects do not auto-grant new tables to service_role.
grant usage on schema public to service_role;
grant select, insert, update, delete on public.settings, public.sources, public.jobs, public.credentials to service_role;
grant usage, select on all sequences in schema public to service_role;
