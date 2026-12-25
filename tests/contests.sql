-- Shine Up contests: nicknames, answers and points of one running show. Separate from live polls.
create table public.contests (
  id uuid primary key default gen_random_uuid(),
  code text not null unique check (code ~ '^[0-9]{5}$'),
  secret_hash text not null,
  phase text not null default 'lobby' check (phase in ('lobby', 'question', 'answer', 'board', 'end')),
  q int not null default 0,
  question text not null default '' check (char_length(question) <= 300),
  options jsonb not null default '[]'::jsonb check (jsonb_typeof(options) = 'array'),
  correct smallint,
  seconds smallint not null default 0,
  starts_at timestamptz,
  removed text[] not null default '{}',
  teams smallint not null default 0 check (teams = 0 or teams between 2 and 6),
  team_scores int[] not null default '{}',
  team_gains int[] not null default '{}',
  team_lock boolean not null default false,
  created_at timestamptz not null default now()
);
create table public.contest_players (
  id bigint generated always as identity primary key,
  contest_id uuid not null references public.contests(id) on delete cascade,
  token_hash text not null,
  name text not null check (char_length(name) between 1 and 18),
  score int not null default 0,
  gain int not null default 0,
  streak smallint not null default 0,
  spent_ms int not null default 0,
  hits smallint not null default 0,
  team smallint,
  quiet smallint not null default 0,
  unique (contest_id, token_hash)
);
create unique index contest_players_name on public.contest_players (contest_id, lower(name));
create table public.contest_answers (
  contest_id uuid not null references public.contests(id) on delete cascade,
  q int not null,
  player_id bigint not null references public.contest_players(id) on delete cascade,
  choice smallint not null,
  ms int not null,
  primary key (contest_id, q, player_id)
);
create index contest_answers_player on public.contest_answers (player_id);
comment on table public.contests is 'Shine Up contests: one per running show. Deleted with its players when the show ends, or after a day.';
comment on table public.contest_players is 'Nicknames and points in a running contest. Deleted when the show ends.';
comment on table public.contest_answers is 'Answers in a running contest. Deleted when the show ends.';
alter table public.contests enable row level security;
alter table public.contest_players enable row level security;
alter table public.contest_answers enable row level security;
revoke all on public.contests, public.contest_players, public.contest_answers from anon, authenticated;

create function public._contest_hash(p text) returns text language sql immutable set search_path to '' as
$$ select encode(sha256(convert_to(p, 'UTF8')), 'hex') $$;

create function public._contest_own(p_code text, p_secret text) returns public.contests
language sql stable security definer set search_path to '' as $$
  select c from public.contests c
   where c.code = p_code and c.secret_hash = public._contest_hash(p_secret) and c.created_at > now() - interval '1 day' $$;

-- What the show sees: every player, how many answered, and the votes once the question is over.
create function public._contest_view(p_id uuid) returns jsonb
language sql stable security definer set search_path to '' as $$
  select jsonb_build_object(
    'phase', c.phase, 'q', c.q,
    'starts_in', (extract(epoch from c.starts_at - clock_timestamp()) * 1000)::int,
    'answered', (select count(*) from public.contest_answers a where a.contest_id = c.id and a.q = c.q),
    'counts', case when c.phase in ('answer', 'board', 'end') then
      (select coalesce(jsonb_agg((select count(*) from public.contest_answers a
                                   where a.contest_id = c.id and a.q = c.q and a.choice = s.i) order by s.i), '[]'::jsonb)
         from generate_series(0, jsonb_array_length(c.options) - 1) s(i)) end,
    'teams', (select coalesce(jsonb_agg(jsonb_build_object('score', coalesce(c.team_scores[t.i + 1], 0), 'gain', coalesce(c.team_gains[t.i + 1], 0),
                 'players', (select count(*) from public.contest_players p where p.contest_id = c.id and p.team = t.i)) order by t.i), '[]'::jsonb)
                from generate_series(0, c.teams - 1) t(i)),
    'players', (select coalesce(jsonb_agg(jsonb_build_object('id', p.id, 'name', p.name, 'score', p.score, 'gain', p.gain,
                                                             'streak', p.streak, 'team', p.team, 'choice', case when c.phase in ('answer', 'board', 'end') then
                  (select a.choice from public.contest_answers a where a.contest_id = c.id and a.q = c.q and a.player_id = p.id) end)
                  order by p.score desc, p.spent_ms, p.id), '[]'::jsonb)
                  from public.contest_players p where p.contest_id = c.id))
    from public.contests c where c.id = p_id $$;

create function public.contest_create(p_secret text) returns text
language plpgsql security definer set search_path to '' as $$
declare new_code text; n int;
begin
  if p_secret is null or char_length(p_secret) not between 20 and 200 then raise exception 'bad secret'; end if;
  delete from public.contests where created_at < now() - interval '1 day';
  select count(*) into n from public.contests where created_at > now() - interval '1 minute';
  if n > 300 then raise exception 'busy'; end if;
  -- The same show asking again (its first answer got lost) gets the contest it already has.
  select code into new_code from public.contests where secret_hash = public._contest_hash(p_secret);
  if found then return new_code; end if;
  loop
    new_code := lpad((floor(random() * 100000))::int::text, 5, '0');
    exit when not exists (select 1 from public.contests where code = new_code);
  end loop;
  insert into public.contests (code, secret_hash) values (new_code, public._contest_hash(p_secret));
  return new_code;
end $$;

create function public.contest_state(p_code text, p_secret text) returns jsonb
language sql stable security definer set search_path to '' as $$
  select public._contest_view(c.id) from public._contest_own(p_code, p_secret) c where c.id is not null $$;

create function public.contest_ask(p_code text, p_secret text, p_q int, p_question text, p_options jsonb,
                                   p_correct int, p_seconds int, p_lead int default 4000) returns jsonb
language plpgsql security definer set search_path to '' as $$
declare c public.contests; n int;
begin
  c := public._contest_own(p_code, p_secret);
  if c.id is null then return null; end if;
  if p_q is null or p_q < 1 or p_q > 500 or p_q < c.q then raise exception 'bad number'; end if;
  if p_q > c.q then
    if p_question is null or char_length(p_question) > 300 then raise exception 'bad question'; end if;
    if jsonb_typeof(p_options) <> 'array' or jsonb_array_length(p_options) not between 2 and 6 then raise exception 'bad options'; end if;
    select count(*) into n from jsonb_array_elements(p_options) e where jsonb_typeof(e) <> 'string' or char_length(e #>> '{}') > 120;
    if n > 0 then raise exception 'bad options'; end if;
    if p_correct is null or p_correct not between 0 and jsonb_array_length(p_options) - 1 then raise exception 'bad answer'; end if;
    if p_seconds is null or p_seconds not between 0 and 600 or p_lead not between 0 and 10000 then raise exception 'bad time'; end if;
    update public.contests set phase = 'question', q = p_q, question = p_question, options = p_options, correct = p_correct,
           seconds = p_seconds, starts_at = clock_timestamp() + make_interval(secs => p_lead / 1000.0), team_gains = '{}'
     where id = c.id and q < p_q;
    update public.contest_players set gain = 0 where contest_id = c.id and gain <> 0;
  end if;
  return public._contest_view(c.id);
end $$;

-- Ends the question and gives the points, once: right answers get 500 to 1000 by speed (1000 without a time limit).
create function public.contest_close(p_code text, p_secret text, p_q int) returns jsonb
language plpgsql security definer set search_path to '' as $$
declare c public.contests;
begin
  c := public._contest_own(p_code, p_secret);
  if c.id is null then return null; end if;
  update public.contests set phase = 'answer' where id = c.id and phase = 'question' and q = p_q;
  if found then
    update public.contest_players p
       set gain = r.points, score = p.score + r.points, streak = case when r.points > 0 then p.streak + 1 else 0 end,
           spent_ms = p.spent_ms + r.ms, hits = p.hits + (r.points > 0)::int,
           quiet = case when r.silent then p.quiet + 1 else 0 end
      from (select m.id, coalesce(a.ms, greatest(c.seconds, 1) * 1000) ms, a.choice is null silent,
                   case when a.choice = c.correct then
                     case when c.seconds = 0 then 1000 else round(1000 - 500.0 * least(a.ms, c.seconds * 1000) / (c.seconds * 1000))::int end
                   else 0 end points
              from public.contest_players m
              left join public.contest_answers a on a.contest_id = c.id and a.q = c.q and a.player_id = m.id
             where m.contest_id = c.id) r
     where p.id = r.id;
    -- A team gets what its players got on average, so its size does not count. Who left two questions in a row without
    -- an answer (a phone that is off, someone who went home) is not counted until the next answer.
    if c.teams > 0 then
      update public.contests t set team_gains = s.gains, team_scores = s.scores
        from (select array_agg(g.gain order by g.i) gains, array_agg(coalesce(c.team_scores[g.i + 1], 0) + g.gain order by g.i) scores
                from (select n.i, coalesce((select round(avg(p.gain))::int from public.contest_players p
                                             where p.contest_id = c.id and p.team = n.i and p.quiet < 2), 0) gain
                        from generate_series(0, c.teams - 1) n(i)) g) s
       where t.id = c.id;
    end if;
  end if;
  return public._contest_view(c.id);
end $$;

create function public.contest_show(p_code text, p_secret text, p_phase text) returns jsonb
language plpgsql security definer set search_path to '' as $$
declare c public.contests;
begin
  c := public._contest_own(p_code, p_secret);
  if c.id is null then return null; end if;
  if p_phase not in ('answer', 'board', 'end') then raise exception 'bad phase'; end if;
  update public.contests set phase = p_phase where id = c.id and phase in ('answer', 'board', 'end');
  return public._contest_view(c.id);
end $$;

create function public.contest_remove(p_code text, p_secret text, p_player bigint) returns jsonb
language plpgsql security definer set search_path to '' as $$
declare c public.contests;
begin
  c := public._contest_own(p_code, p_secret);
  if c.id is null then return null; end if;
  -- The name stays out: whoever had it can come back with another one.
  update public.contests set removed = removed || (select lower(name) from public.contest_players where contest_id = c.id and id = p_player)
   where id = c.id and exists (select 1 from public.contest_players where contest_id = c.id and id = p_player);
  delete from public.contest_players where contest_id = c.id and id = p_player;
  return public._contest_view(c.id);
end $$;

-- Teams, until the first question: everyone is dealt out by chance, and can change on the phone unless it is locked.
create function public.contest_teams(p_code text, p_secret text, p_count int, p_shuffle boolean default false, p_lock boolean default false) returns jsonb
language plpgsql security definer set search_path to '' as $$
declare c public.contests;
begin
  c := public._contest_own(p_code, p_secret);
  if c.id is null then return null; end if;
  if p_count is null or p_count not in (0, 2, 3, 4, 5, 6) then raise exception 'bad teams'; end if;
  update public.contests set teams = p_count, team_lock = p_count > 0 and coalesce(p_lock, false), team_scores = '{}', team_gains = '{}'
   where id = c.id and phase = 'lobby';
  if found and (c.teams <> p_count or p_shuffle) then
    update public.contest_players p set team = case when p_count > 0 then r.n % p_count end
      from (select m.id, (row_number() over (order by random()) - 1)::int n from public.contest_players m where m.contest_id = c.id) r
     where p.id = r.id;
  end if;
  return public._contest_view(c.id);
end $$;

create function public.contest_move(p_code text, p_secret text, p_player bigint, p_team int) returns jsonb
language plpgsql security definer set search_path to '' as $$
declare c public.contests;
begin
  c := public._contest_own(p_code, p_secret);
  if c.id is null then return null; end if;
  if c.phase = 'lobby' and p_team between 0 and c.teams - 1 then
    update public.contest_players set team = p_team where contest_id = c.id and id = p_player;
  end if;
  return public._contest_view(c.id);
end $$;

create function public.contest_end(p_code text, p_secret text) returns boolean
language plpgsql security definer set search_path to '' as $$
declare c public.contests;
begin
  c := public._contest_own(p_code, p_secret);
  if c.id is null then return false; end if;
  delete from public.contests where id = c.id;
  return true;
end $$;

-- What a phone sees. The right answer is told only once the question is over.
create function public.contest_me(p_code text, p_token text) returns jsonb
language plpgsql stable security definer set search_path to '' as $$
declare c public.contests; p public.contest_players; a public.contest_answers; n int; place int; team_place int; team_total int;
begin
  select * into c from public.contests where code = p_code and created_at > now() - interval '1 day';
  if not found then return null; end if;
  select count(*) into n from public.contest_players where contest_id = c.id;
  select * into p from public.contest_players where contest_id = c.id and token_hash = public._contest_hash(p_token);
  if not found then return jsonb_build_object('phase', c.phase, 'joined', false, 'full', n >= 200); end if;
  select * into a from public.contest_answers where contest_id = c.id and q = c.q and player_id = p.id;
  select 1 + count(*) into place from public.contest_players o where o.contest_id = c.id
     and (o.score, -o.spent_ms, -o.id) > (p.score, -p.spent_ms, -p.id);
  if p.team is not null then
    select 1 + count(*) filter (where t.score > coalesce(c.team_scores[p.team + 1], 0)), count(*) into team_place, team_total
      from (select g.i, coalesce(c.team_scores[g.i + 1], 0) score from generate_series(0, c.teams - 1) g(i)) t
     where t.score > 0 or exists (select 1 from public.contest_players o where o.contest_id = c.id and o.team = t.i);
  end if;
  return jsonb_build_object('joined', true, 'phase', c.phase, 'q', c.q, 'name', p.name, 'score', p.score, 'hits', p.hits,
      'place', place, 'total', n, 'picked', a.choice, 'wait', case when n > 60 then 2000 else 1000 end)
    || case when p.team is not null then jsonb_build_object('team', p.team, 'teams', c.teams, 'team_place', team_place, 'team_total', team_total,
         'team_score', coalesce(c.team_scores[p.team + 1], 0), 'team_gain', coalesce(c.team_gains[p.team + 1], 0), 'locked', c.team_lock) else '{}'::jsonb end
    || case when c.phase = 'question' then jsonb_build_object('question', c.question, 'options', c.options, 'seconds', c.seconds,
         'starts_in', (extract(epoch from c.starts_at - clock_timestamp()) * 1000)::int) else '{}'::jsonb end
    || case when c.phase in ('answer', 'board', 'end') then jsonb_build_object('gain', p.gain, 'streak', p.streak,
         'right', a.choice is not null and a.choice = c.correct, 'answer', c.options -> c.correct::int) else '{}'::jsonb end;
end $$;

create function public.contest_join(p_code text, p_token text, p_name text) returns text
language plpgsql security definer set search_path to '' as $$
declare c public.contests; clean text; n int; mine bigint;
begin
  if p_token is null or char_length(p_token) not between 16 and 100 then return 'bad'; end if;
  select * into c from public.contests where code = p_code and created_at > now() - interval '1 day' and phase <> 'end' for update;
  if not found then return 'gone'; end if;
  select id into mine from public.contest_players where contest_id = c.id and token_hash = public._contest_hash(p_token);
  if mine is not null and c.phase <> 'lobby' then return 'ok'; end if;   -- the name can be corrected until the first question
  clean := btrim(regexp_replace(regexp_replace(coalesce(p_name, ''), '[[:cntrl:]\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]', '', 'g'), '\s+', ' ', 'g'));
  if char_length(clean) not between 1 and 18 then return 'bad'; end if;
  if lower(clean) = any(c.removed) then return 'removed'; end if;
  if mine is not null then
    if exists (select 1 from public.contest_players where contest_id = c.id and lower(name) = lower(clean) and id <> mine) then return 'taken'; end if;
    update public.contest_players set name = clean where id = mine;
    return 'ok';
  end if;
  select count(*) into n from public.contest_players where contest_id = c.id;
  if n >= 200 then return 'full'; end if;
  insert into public.contest_players (contest_id, token_hash, name, team)       -- a newcomer goes to the smallest team
  values (c.id, public._contest_hash(p_token), clean,
          (select t.i from generate_series(0, c.teams - 1) t(i)
            order by (select count(*) from public.contest_players m where m.contest_id = c.id and m.team = t.i), t.i limit 1))
  on conflict do nothing;
  if not found then return 'taken'; end if;
  return 'ok';
end $$;

create function public.contest_team(p_code text, p_token text, p_team int) returns text
language plpgsql security definer set search_path to '' as $$
declare c public.contests;
begin
  select * into c from public.contests where code = p_code and created_at > now() - interval '1 day' for share;
  if not found then return 'gone'; end if;
  if c.phase <> 'lobby' or c.team_lock then return 'late'; end if;
  if p_team is null or p_team not between 0 and c.teams - 1 then return 'bad'; end if;
  update public.contest_players set team = p_team where contest_id = c.id and token_hash = public._contest_hash(p_token);
  if not found then return 'out'; end if;
  return 'ok';
end $$;

create function public.contest_answer(p_code text, p_token text, p_q int, p_choice int) returns text
language plpgsql security definer set search_path to '' as $$
declare c public.contests; who bigint; took int;
begin
  -- A share lock: an answer is either in before the question closes, or late; never half counted.
  select * into c from public.contests where code = p_code and created_at > now() - interval '1 day' for share;
  if not found then return 'gone'; end if;
  select id into who from public.contest_players where contest_id = c.id and token_hash = public._contest_hash(p_token);
  if not found then return 'out'; end if;
  took := (extract(epoch from clock_timestamp() - c.starts_at) * 1000)::int;
  if c.phase <> 'question' or c.q <> p_q or took < -300 or (c.seconds > 0 and took > c.seconds * 1000 + 1200) then return 'late'; end if;
  if p_choice is null or p_choice not between 0 and jsonb_array_length(c.options) - 1 then return 'bad'; end if;
  insert into public.contest_answers (contest_id, q, player_id, choice, ms) values (c.id, c.q, who, p_choice, greatest(0, took))
  on conflict do nothing;
  return 'ok';
end $$;

revoke execute on function public._contest_hash(text), public._contest_own(text, text), public._contest_view(uuid) from public, anon, authenticated;
revoke execute on function public.contest_create(text), public.contest_state(text, text), public.contest_ask(text, text, int, text, jsonb, int, int, int),
  public.contest_close(text, text, int), public.contest_show(text, text, text), public.contest_remove(text, text, bigint), public.contest_teams(text, text, int, boolean, boolean), public.contest_move(text, text, bigint, int),
  public.contest_end(text, text), public.contest_me(text, text), public.contest_join(text, text, text), public.contest_answer(text, text, int, int), public.contest_team(text, text, int) from public;
grant execute on function public.contest_create(text), public.contest_state(text, text), public.contest_ask(text, text, int, text, jsonb, int, int, int),
  public.contest_close(text, text, int), public.contest_show(text, text, text), public.contest_remove(text, text, bigint), public.contest_teams(text, text, int, boolean, boolean), public.contest_move(text, text, bigint, int),
  public.contest_end(text, text), public.contest_me(text, text), public.contest_join(text, text, text), public.contest_answer(text, text, int, int), public.contest_team(text, text, int)
  to anon, authenticated;
