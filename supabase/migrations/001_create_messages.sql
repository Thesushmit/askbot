create table if not exists public.messages (
    id          uuid primary key default gen_random_uuid(),
    session_id  uuid not null,
    role        text not null check (role in ('user', 'assistant')),
    content     text not null check (char_length(content) <= 8000),
    provider    text,
    model       text,
    created_at  timestamptz not null default now()
);

create index if not exists idx_messages_session_created
    on public.messages (session_id, created_at);

-- Defence in depth: no public policies, so browser/publishable keys get no access.
alter table public.messages enable row level security;
