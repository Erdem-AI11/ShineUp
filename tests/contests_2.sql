-- Shine Up contests, second step: several right answers, typed answers, and choices shuffled on each phone.
-- A right answer and a given answer are now jsonb: 1, or [0, 2], or the words that were typed.
alter table public.contests alter column correct type jsonb using to_jsonb(correct),
  add column typed boolean not null default false, add column shuffled boolean not null default false;
alter table public.contest_answers alter column choice type jsonb using to_jsonb(choice);

-- Typed answers are the same without regard to capitals, accents, quotation marks and a full stop at the end.
create function public._contest_fold(p text) returns text language sql immutable set search_path to '' as $$
  select coalesce(nullif(btrim(regexp_replace(translate(
    lower(replace(replace(regexp_replace(normalize(p, NFKD), '[\u0300-\u036f]', '', 'g'), U&'\0131', 'i'), U&'\00df', 'ss')),
    U&',''"\2018\2019\201C\201D', '.'), '\s+', ' ', 'g'), ' .!?;:'), ''), btrim(p)) $$;

-- How much of an answer is right, 0 to 1. Of several, each right one counts and each wrong one takes one away.
create function public._contest_share(p_correct jsonb, p_typed boolean, p_options jsonb, p_choice jsonb) returns numeric
language sql immutable set search_path to '' as $$
  select case when p_choice is null then 0
    when p_typed then (exists (select 1 from jsonb_array_elements_text(p_options) o
                                where public._contest_fold(o) = public._contest_fold(p_choice #>> '{}')))::int
    when jsonb_typeof(p_correct) = 'array' then
      (select greatest(0, 2 * count(*) filter (where p_correct @> e) - count(*))::numeric / jsonb_array_length(p_correct)
         from jsonb_array_elements(p_choice) e)
    else (p_choice = p_correct)::int end $$;

create or replace function public._contest_view(p_id uuid) returns jsonb
language sql stable security definer set search_path to '' as $$
  select jsonb_build_object(
    'phase', c.phase, 'q', c.q,
    'starts_in', (extract(epoch from c.starts_at - clock_timestamp()) * 1000)::int,
    'answered', (select count(*) from public.contest_answers a where a.contest_id = c.id and a.q = c.q),
    'counts', case when c.phase in ('answer', 'board', 'end') then
      (select coalesce(jsonb_agg((select count(*) from public.contest_answers a
                                   where a.contest_id = c.id and a.q = c.q and a.choice @> to_jsonb(s.i)) order by s.i), '[]'::jsonb)
         from generate_series(0, case when c.typed then 0 else jsonb_array_length(c.options) end - 1) s(i)) end,
    'teams', (select coalesce(jsonb_agg(jsonb_build_object('score', coalesce(c.team_scores[t.i + 1], 0), 'gain', coalesce(c.team_gains[t.i + 1], 0),
                 'players', (select count(*) from public.contest_players p where p.contest_id = c.id and p.team = t.i)) order by t.i), '[]'::jsonb)
                from generate_series(0, c.teams - 1) t(i)),
    'players', (select coalesce(jsonb_agg(jsonb_build_object('id', p.id, 'name', p.name, 'score', p.score, 'gain', p.gain,
                                                             'streak', p.streak, 'team', p.team, 'choice', a.choice,
                                                             'share', case when a.choice is not null then
                                                                public._contest_share(c.correct, c.typed, c.options, a.choice) end)
                  order by p.score desc, p.spent_ms, p.id), '[]'::jsonb)
                  from public.contest_players p
                  left join public.contest_answers a on c.phase in ('answer', 'board', 'end') and a.contest_id = c.id and a.q = c.q and a.player_id = p.id
                 where p.contest_id = c.id))
    from public.contests c where c.id = p_id $$;

drop function public.contest_ask(text, text, int, text, jsonb, int, int, int);
create function public.contest_ask(p_code text, p_secret text, p_q int, p_question text, p_options jsonb, p_correct jsonb default null,
                                   p_seconds int default 0, p_lead int default 4000, p_typed boolean default false,
                                   p_shuffled boolean default false) returns jsonb
language plpgsql security definer set search_path to '' as $$
declare c public.contests; n int; rights jsonb;
begin
  c := public._contest_own(p_code, p_secret);
  if c.id is null then return null; end if;
  if p_q is null or p_q < 1 or p_q > 500 or p_q < c.q then raise exception 'bad number'; end if;
  if p_q > c.q then
    if p_question is null or char_length(p_question) > 300 then raise exception 'bad question'; end if;
    if p_options is null or jsonb_typeof(p_options) <> 'array'
       or jsonb_array_length(p_options) not between (case when p_typed then 1 else 2 end) and 6 then raise exception 'bad options'; end if;
    select count(*) into n from jsonb_array_elements(p_options) e where jsonb_typeof(e) <> 'string' or char_length(e #>> '{}') not between 1 and 120;
    if n > 0 then raise exception 'bad options'; end if;
    if p_typed then rights := null;
    else
      rights := case when jsonb_typeof(p_correct) = 'array' then p_correct else jsonb_build_array(p_correct) end;
      select count(*) into n from jsonb_array_elements(rights) e where not coalesce(e #>> '{}' ~ '^[0-5]$', false);
      if n > 0 or jsonb_array_length(rights) = 0 then raise exception 'bad answer'; end if;
      select count(*) into n from jsonb_array_elements_text(rights) e where e::int >= jsonb_array_length(p_options);
      if n > 0 or (select count(distinct e) from jsonb_array_elements(rights) e) < jsonb_array_length(rights) then raise exception 'bad answer'; end if;
    end if;
    if p_seconds is null or p_seconds not between 0 and 600 or p_lead not between 0 and 10000 then raise exception 'bad time'; end if;
    update public.contests set phase = 'question', q = p_q, question = p_question, options = p_options,
           correct = case when not p_typed then p_correct end, typed = coalesce(p_typed, false), shuffled = coalesce(p_shuffled, false),
           seconds = p_seconds, starts_at = clock_timestamp() + make_interval(secs => p_lead / 1000.0), team_gains = '{}'
     where id = c.id and q < p_q;
    update public.contest_players set gain = 0 where contest_id = c.id and gain <> 0;
  end if;
  return public._contest_view(c.id);
end $$;

-- Ends the question and gives the points, once: a right answer gets 500 to 1000 by speed (1000 without a time limit),
-- a partly right one its share of that.
create or replace function public.contest_close(p_code text, p_secret text, p_q int) returns jsonb
language plpgsql security definer set search_path to '' as $$
declare c public.contests;
begin
  c := public._contest_own(p_code, p_secret);
  if c.id is null then return null; end if;
  update public.contests set phase = 'answer' where id = c.id and phase = 'question' and q = p_q;
  if found then
    update public.contest_players p
       set gain = r.points, score = p.score + r.points, streak = case when r.share = 1 then p.streak + 1 else 0 end,
           spent_ms = p.spent_ms + r.ms, hits = p.hits + (r.share = 1)::int,
           quiet = case when r.silent then p.quiet + 1 else 0 end
      from (select g.*, round(g.share * case when c.seconds = 0 then 1000
                              else 1000 - 500.0 * least(g.ms, c.seconds * 1000) / (c.seconds * 1000) end)::int points
              from (select m.id, coalesce(a.ms, greatest(c.seconds, 1) * 1000) ms, a.choice is null silent,
                           public._contest_share(c.correct, c.typed, c.options, a.choice) share
                      from public.contest_players m
                      left join public.contest_answers a on a.contest_id = c.id and a.q = c.q and a.player_id = m.id
                     where m.contest_id = c.id) g) r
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

-- What a phone sees. The right answer is told only once the question is over; so are the accepted ones of a typed answer.
create or replace function public.contest_me(p_code text, p_token text) returns jsonb
language plpgsql stable security definer set search_path to '' as $$
declare c public.contests; p public.contest_players; a public.contest_answers; n int; place int; team_place int; team_total int; share numeric;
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
  if c.phase in ('answer', 'board', 'end') then share := public._contest_share(c.correct, c.typed, c.options, a.choice); end if;
  return jsonb_build_object('joined', true, 'phase', c.phase, 'q', c.q, 'name', p.name, 'score', p.score, 'hits', p.hits,
      'place', place, 'total', n, 'picked', a.choice, 'wait', case when n > 60 then 2000 else 1000 end)
    || case when p.team is not null then jsonb_build_object('team', p.team, 'teams', c.teams, 'team_place', team_place, 'team_total', team_total,
         'team_score', coalesce(c.team_scores[p.team + 1], 0), 'team_gain', coalesce(c.team_gains[p.team + 1], 0), 'locked', c.team_lock) else '{}'::jsonb end
    || case when c.phase = 'question' then jsonb_build_object('question', c.question, 'seconds', c.seconds, 'shuffled', c.shuffled,
         'options', case when c.typed then '[]'::jsonb else c.options end,
         'kind', case when c.typed then 'typed' when jsonb_typeof(c.correct) = 'array' then 'many' else 'one' end,
         'starts_in', (extract(epoch from c.starts_at - clock_timestamp()) * 1000)::int) else '{}'::jsonb end
    || case when share is not null then jsonb_build_object('gain', p.gain, 'streak', p.streak, 'right', share = 1, 'share', share,
         'answer', case when c.typed then c.options ->> 0
           else (select string_agg(c.options ->> e::int, ' / ' order by e::int)
                   from jsonb_array_elements_text(case when jsonb_typeof(c.correct) = 'array' then c.correct else jsonb_build_array(c.correct) end) e) end)
       else '{}'::jsonb end;
end $$;

drop function public.contest_answer(text, text, int, int);
create function public.contest_answer(p_code text, p_token text, p_q int, p_choice jsonb) returns text
language plpgsql security definer set search_path to '' as $$
declare c public.contests; who bigint; took int; given jsonb; words text; n int;
begin
  -- A share lock: an answer is either in before the question closes, or late; never half counted.
  select * into c from public.contests where code = p_code and created_at > now() - interval '1 day' for share;
  if not found then return 'gone'; end if;
  select id into who from public.contest_players where contest_id = c.id and token_hash = public._contest_hash(p_token);
  if not found then return 'out'; end if;
  took := (extract(epoch from clock_timestamp() - c.starts_at) * 1000)::int;
  if c.phase <> 'question' or c.q <> p_q or took < -300 or (c.seconds > 0 and took > c.seconds * 1000 + 1200) then return 'late'; end if;
  if c.typed then
    if p_choice is null or jsonb_typeof(p_choice) <> 'string' then return 'bad'; end if;
    words := btrim(regexp_replace(regexp_replace(p_choice #>> '{}', '[[:cntrl:]]', '', 'g'), '\s+', ' ', 'g'));
    if char_length(words) not between 1 and 60 then return 'bad'; end if;
    given := to_jsonb(words);
  else
    if p_choice is null then return 'bad'; end if;
    given := case when jsonb_typeof(p_choice) = 'array' then p_choice else jsonb_build_array(p_choice) end;
    if jsonb_array_length(given) not between 1 and 6 then return 'bad'; end if;
    select count(*) into n from jsonb_array_elements(given) e where jsonb_typeof(e) <> 'number' or not (e #>> '{}' ~ '^[0-5]$');
    if n > 0 then return 'bad'; end if;
    select jsonb_agg(distinct e) into given from jsonb_array_elements(given) e;
    if (given ->> -1)::int >= jsonb_array_length(c.options) then return 'bad'; end if;
    if jsonb_typeof(c.correct) <> 'array' then
      if jsonb_array_length(given) <> 1 or jsonb_typeof(p_choice) = 'array' then return 'bad'; end if;
      given := given -> 0;
    end if;
  end if;
  insert into public.contest_answers (contest_id, q, player_id, choice, ms) values (c.id, c.q, who, given, greatest(0, took))
  on conflict do nothing;
  return 'ok';
end $$;

revoke execute on function public._contest_fold(text), public._contest_share(jsonb, boolean, jsonb, jsonb), public._contest_view(uuid) from public, anon, authenticated;
revoke execute on function public.contest_ask(text, text, int, text, jsonb, jsonb, int, int, boolean, boolean),
  public.contest_answer(text, text, int, jsonb) from public;
grant execute on function public.contest_ask(text, text, int, text, jsonb, jsonb, int, int, boolean, boolean),
  public.contest_answer(text, text, int, jsonb) to anon, authenticated;
