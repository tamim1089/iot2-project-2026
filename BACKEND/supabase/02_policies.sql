-- ============================================================
-- Row Level Security
-- Dashboard users: authenticated, read + manage roster/sessions/commands.
-- The Pi: uses the SERVICE ROLE key, which bypasses RLS entirely.
-- ============================================================

alter table public.students          enable row level security;
alter table public.sessions          enable row level security;
alter table public.registrations     enable row level security;
alter table public.attendance_events enable row level security;
alter table public.anomalies         enable row level security;
alter table public.commands          enable row level security;

-- Authenticated teachers can read everything
create policy "auth read students"     on public.students          for select to authenticated using (true);
create policy "auth read sessions"     on public.sessions          for select to authenticated using (true);
create policy "auth read regs"         on public.registrations     for select to authenticated using (true);
create policy "auth read attendance"   on public.attendance_events for select to authenticated using (true);
create policy "auth read anomalies"    on public.anomalies         for select to authenticated using (true);
create policy "auth read commands"     on public.commands          for select to authenticated using (true);

-- Authenticated teachers manage roster, sessions, and issue commands
create policy "auth write students"  on public.students for all to authenticated using (true) with check (true);
create policy "auth write sessions"  on public.sessions for all to authenticated using (true) with check (true);
create policy "auth write commands"  on public.commands for all to authenticated using (true) with check (true);

-- registrations/attendance/anomalies are written by the Pi (service role),
-- so no authenticated write policy is needed for them.
