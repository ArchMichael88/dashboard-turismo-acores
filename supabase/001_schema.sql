-- Esquema do dashboard de turismo dos Açores (dados SREA)

create schema if not exists privado;
revoke all on schema privado from public, anon, authenticated;

-- Token de ingestão (só o hash fica guardado)
create table if not exists privado.ingest_token (
  id int primary key default 1 check (id = 1),
  token_hash text not null
);

create table if not exists privado.staging (
  fonte text not null,
  folha text not null,
  serie text not null,
  periodo text not null,
  valor double precision not null
);

-- Dados publicados (leitura pública)
create table if not exists public.series (
  fonte text not null,
  folha text not null,
  serie text not null,
  periodo text not null,          -- 'AAAA-MM' ou 'AAAA'
  valor double precision not null,
  atualizado_em timestamptz not null default now(),
  primary key (fonte, folha, serie, periodo)
);
create index if not exists series_periodo_idx on public.series (periodo);

create table if not exists public.ficheiros (
  fonte text primary key,
  nome_original text,
  url text,
  modificado_srea text,
  descarregado_em timestamptz not null default now()
);

create table if not exists public.execucoes (
  id bigint generated always as identity primary key,
  inicio timestamptz not null default now(),
  fim timestamptz,
  linhas int
);

alter table public.series enable row level security;
alter table public.ficheiros enable row level security;
alter table public.execucoes enable row level security;

create policy leitura_publica on public.series for select to anon, authenticated using (true);
create policy leitura_publica on public.ficheiros for select to anon, authenticated using (true);
create policy leitura_publica on public.execucoes for select to anon, authenticated using (true);

create extension if not exists pgcrypto with schema extensions;

create or replace function privado.check_token(p_token text) returns void
language plpgsql security definer set search_path = '' as $$
begin
  if not exists (select 1 from privado.ingest_token
                 where token_hash = encode(extensions.digest(p_token, 'sha256'), 'hex')) then
    raise exception 'token inválido' using errcode = '28000';
  end if;
end $$;

create or replace function public.ingest_begin(p_token text, p_fontes text[], p_manifest jsonb)
returns void language plpgsql security definer set search_path = '' as $$
declare k text; v jsonb;
begin
  perform privado.check_token(p_token);
  delete from privado.staging where true;
  for k, v in select * from jsonb_each(p_manifest) loop
    insert into public.ficheiros (fonte, nome_original, url, modificado_srea, descarregado_em)
    values (k, v->>'name', v->>'url', v->>'modified', now())
    on conflict (fonte) do update set nome_original = excluded.nome_original, url = excluded.url,
      modificado_srea = excluded.modificado_srea, descarregado_em = excluded.descarregado_em;
  end loop;
  insert into public.execucoes default values;
end $$;

create or replace function public.ingest_series(p_token text, p_rows jsonb)
returns void language plpgsql security definer set search_path = '' as $$
begin
  perform privado.check_token(p_token);
  insert into privado.staging (fonte, folha, serie, periodo, valor)
  select r->>'fonte', r->>'folha', r->>'serie', r->>'periodo', (r->>'valor')::double precision
  from jsonb_array_elements(p_rows) r;
end $$;

create or replace function public.ingest_end(p_token text)
returns void language plpgsql security definer set search_path = '' as $$
declare n int;
begin
  perform privado.check_token(p_token);
  -- Upsert: o SREA só publica os 2 últimos anos, por isso o histórico vai-se acumulando aqui.
  insert into public.series (fonte, folha, serie, periodo, valor, atualizado_em)
  select distinct on (fonte, folha, serie, periodo) fonte, folha, serie, periodo, valor, now()
  from privado.staging order by fonte, folha, serie, periodo
  on conflict (fonte, folha, serie, periodo)
  do update set valor = excluded.valor, atualizado_em = excluded.atualizado_em
  where public.series.valor is distinct from excluded.valor;
  get diagnostics n = row_count;
  delete from privado.staging where true;
  update public.execucoes set fim = now(), linhas = n
  where id = (select max(id) from public.execucoes);
end $$;

revoke all on function privado.check_token(text) from public;
revoke all on function public.ingest_begin(text, text[], jsonb) from public, anon, authenticated;
revoke all on function public.ingest_series(text, jsonb) from public, anon, authenticated;
revoke all on function public.ingest_end(text) from public, anon, authenticated;
grant execute on function public.ingest_begin(text, text[], jsonb) to anon;
grant execute on function public.ingest_series(text, jsonb) to anon;
grant execute on function public.ingest_end(text) to anon;
