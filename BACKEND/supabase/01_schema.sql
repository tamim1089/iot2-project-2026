-- ============================================================
-- CEN425 Secure Attendance — Supabase schema
-- Run in Supabase SQL editor (Database → SQL → New query).
-- ============================================================

create table if not exists public.students (
    id           bigint generated always as identity primary key,
    student_id   text not null unique,
    name         text not null,
    email        text,
    course_id    text not null default 'CEN425',
    created_at   timestamptz not null default now()
);

create table if not exists public.sessions (
    id            bigint generated always as identity primary key,
    course_id     text not null default 'CEN425',
    session_code  text not null,
    class_date    date not null,
    start_time    text not null,
    created_at    timestamptz not null default now(),
    unique (course_id, session_code)
);

create table if not exists public.registrations (
    student_id    text primary key references public.students(student_id) on delete cascade,
    registered    boolean not null default false,
    sample_count  int not null default 0,
    registered_at timestamptz
);

create table if not exists public.attendance_events (
    id             bigint generated always as identity primary key,
    student_id     text,
    student_name   text,
    session_code   text,
    status         text not null,
    arrival_status text,
    detail         text,
    created_at     timestamptz not null default now()
);

create table if not exists public.anomalies (
    id           bigint generated always as identity primary key,
    kind         text not null,
    message      text,
    student_id   text,
    session_code text,
    created_at   timestamptz not null default now()
);

create table if not exists public.commands (
    id           bigint generated always as identity primary key,
    action       text not null,
    student_id   text,
    payload      jsonb,
    status       text not null default 'pending',
    result       text,
    created_at   timestamptz not null default now(),
    updated_at   timestamptz not null default now()
);

create index if not exists idx_att_created on public.attendance_events (created_at desc);
create index if not exists idx_anom_created on public.anomalies (created_at desc);
create index if not exists idx_cmd_status on public.commands (status, created_at);

alter publication supabase_realtime add table public.attendance_events;
alter publication supabase_realtime add table public.anomalies;
alter publication supabase_realtime add table public.commands;
alter publication supabase_realtime add table public.registrations;
