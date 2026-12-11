-- Correção: o Supabase recusa DELETE sem WHERE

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

