-- Shine Up live word clouds: words sent from phones during one running show. Separate from polls and contests.
create table public.clouds (
  id uuid primary key default gen_random_uuid(),
  code text not null unique check (code ~ '^[0-9]{7}$'),
  secret_hash text not null,
  question text not null default '' check (char_length(question) <= 200),
  most smallint not null default 3 check (most between 1 and 5),
  open boolean not null default true,
  created_at timestamptz not null default now()
);
create table public.cloud_words (
  id bigint generated always as identity primary key,
  cloud_id uuid not null references public.clouds(id) on delete cascade,
  token_hash text not null,
  word text not null check (char_length(word) between 1 and 30),
  fold text not null,
  unique (cloud_id, token_hash, fold)
);
create index clouds_created on public.clouds (created_at);
comment on table public.clouds is 'Shine Up live word clouds: one per running show. Deleted with its words when the show ends, or after a day.';
comment on table public.cloud_words is 'Words sent to a running word cloud. Deleted when the show ends.';
alter table public.clouds enable row level security;
alter table public.cloud_words enable row level security;
revoke all on public.clouds, public.cloud_words from anon, authenticated;

create function public._cloud_hash(p text) returns text language sql immutable set search_path to '' as
$$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;

-- The same word from one phone in other capitals is the same word; i, ı, I and İ count as one here only.
create function public._cloud_fold(p text) returns text language sql immutable set search_path to '' as
$$ select lower(translate(p, 'İIı', 'iii')) $$;

create function public._cloud_own(p_code text, p_secret text) returns public.clouds
language sql stable security definer set search_path to '' as $$
  select c from public.clouds c
   where c.code = p_code and c.secret_hash = public._cloud_hash(p_secret) and c.created_at > now() - interval '1 day' $$;

create function public.cloud_create(p_secret text, p_question text default '', p_most int default 3) returns text
language plpgsql security definer set search_path to '' as $$
declare new_code text; n int;
begin
  if p_secret is null or char_length(p_secret) not between 20 and 200 then raise exception 'bad secret'; end if;
  if p_most is null or p_most not between 1 and 5 then raise exception 'bad number'; end if;
  if char_length(coalesce(p_question, '')) > 200 then raise exception 'bad question'; end if;
  delete from public.clouds where created_at < now() - interval '1 day';
  select count(*) into n from public.clouds where created_at > now() - interval '1 minute';
  if n > 300 then raise exception 'busy'; end if;
  -- The same show asking again (its first answer got lost) gets the cloud it already has.
  select code into new_code from public.clouds where secret_hash = public._cloud_hash(p_secret);
  if found then return new_code; end if;
  loop
    new_code := lpad((floor(random() * 10000000))::int::text, 7, '0');
    exit when not exists (select 1 from public.clouds where code = new_code);
  end loop;
  insert into public.clouds (code, secret_hash, question, most)
  values (new_code, public._cloud_hash(p_secret), coalesce(p_question, ''), p_most);
  return new_code;
end $$;

-- What the show sees. The words come only when there are others than the p_seen ones it knows.
create function public.cloud_state(p_code text, p_secret text, p_seen int default -1) returns jsonb
language plpgsql stable security definer set search_path to '' as $$
declare c public.clouds; n int; made jsonb;
begin
  c := public._cloud_own(p_code, p_secret);
  if c.id is null then return null; end if;
  select count(*) into n from public.cloud_words where cloud_id = c.id;
  made := jsonb_build_object('open', c.open, 'count', n);
  if n = coalesce(p_seen, -1) then return made; end if;
  return made || jsonb_build_object(
    'people', (select count(distinct token_hash) from public.cloud_words where cloud_id = c.id),
    'words', (select coalesce(jsonb_agg(jsonb_build_array(w.word, w.often) order by w.often desc, w.first), '[]'::jsonb)
                from (select word, count(*) often, min(id) as first from public.cloud_words where cloud_id = c.id
                       group by word order by count(*) desc, min(id) limit 400) w));
end $$;

create function public.cloud_open(p_code text, p_secret text, p_open boolean) returns jsonb
language plpgsql security definer set search_path to '' as $$
declare c public.clouds;
begin
  c := public._cloud_own(p_code, p_secret);
  if c.id is null then return null; end if;
  update public.clouds set open = coalesce(p_open, false) where id = c.id;
  return public.cloud_state(p_code, p_secret, -1);
end $$;

create function public.cloud_end(p_code text, p_secret text) returns boolean
language plpgsql security definer set search_path to '' as $$
declare c public.clouds;
begin
  c := public._cloud_own(p_code, p_secret);
  if c.id is null then return false; end if;
  delete from public.clouds where id = c.id;
  return true;
end $$;

-- What a phone sees: the question and its own words, nobody else's.
create function public.cloud_info(p_code text, p_token text) returns jsonb
language sql stable security definer set search_path to '' as $$
  select jsonb_build_object('question', c.question, 'open', c.open, 'most', c.most,
    'mine', (select coalesce(jsonb_agg(w.word order by w.id), '[]'::jsonb) from public.cloud_words w
              where w.cloud_id = c.id and w.token_hash = public._cloud_hash(p_token)))
    from public.clouds c where c.code = p_code and c.created_at > now() - interval '1 day' $$;

create function public.cloud_send(p_code text, p_token text, p_word text) returns text
language plpgsql security definer set search_path to '' as $$
declare c public.clouds; clean text; n int; who text;
begin
  if p_token is null or char_length(p_token) not between 16 and 100 then return 'bad'; end if;
  if p_word is null or char_length(p_word) > 200 then return 'bad'; end if;
  select * into c from public.clouds where code = p_code and created_at > now() - interval '1 day' for share;
  if not found then return 'gone'; end if;
  if not c.open then return 'closed'; end if;
  clean := btrim(regexp_replace(regexp_replace(p_word, '[[:cntrl:]\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]', '', 'g'), '\s+', ' ', 'g'));
  clean := btrim(clean, ' .,;:!?"');
  if char_length(clean) not between 1 and 30 then return 'bad'; end if;
  who := public._cloud_hash(p_token);
  perform pg_advisory_xact_lock(hashtextextended(c.id::text || who, 0));      -- one phone cannot get past its number by hurrying
  select count(*) into n from public.cloud_words where cloud_id = c.id and token_hash = who;
  if exists (select 1 from public.cloud_words where cloud_id = c.id and token_hash = who and fold = public._cloud_fold(clean)) then return 'again'; end if;
  if n >= c.most then return 'full'; end if;
  if (select count(*) from public.cloud_words where cloud_id = c.id) >= 3000 then return 'full'; end if;
  insert into public.cloud_words (cloud_id, token_hash, word, fold) values (c.id, who, clean, public._cloud_fold(clean)) on conflict do nothing;
  return 'ok';
end $$;

revoke execute on function public._cloud_hash(text), public._cloud_fold(text), public._cloud_own(text, text) from public, anon, authenticated;
revoke execute on function public.cloud_create(text, text, int), public.cloud_state(text, text, int), public.cloud_open(text, text, boolean),
  public.cloud_end(text, text), public.cloud_info(text, text), public.cloud_send(text, text, text) from public;
grant execute on function public.cloud_create(text, text, int), public.cloud_state(text, text, int), public.cloud_open(text, text, boolean),
  public.cloud_end(text, text), public.cloud_info(text, text), public.cloud_send(text, text, text) to anon, authenticated;
