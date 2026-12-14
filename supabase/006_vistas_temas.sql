-- Novos separadores (Habitação, Ilhas, Produção, Sociedade/Contas, Visitação): formato longo, contas no site.
-- Uma vista por separador para que cada uma carregue em paralelo e com poucas páginas.
create or replace view public.v_habitacao with (security_invoker = true) as
select fonte, folha, serie, periodo, valor::float as valor from public.series
where fonte like 'HAB-%' and periodo >= to_char(current_date - interval '6 years', 'YYYY');

create or replace view public.v_populacao with (security_invoker = true) as
select fonte, folha, serie, periodo, valor::float as valor from public.series
where fonte like 'POP-%';

create or replace view public.v_producao with (security_invoker = true) as
select fonte, folha, serie, periodo, valor::float as valor from public.series
where fonte like 'EXP-%' and periodo >= to_char(current_date - interval '4 years', 'YYYY');

create or replace view public.v_sociedade with (security_invoker = true) as
select fonte, folha, serie, periodo, valor::float as valor from public.series
where (fonte like 'CUS-%' or fonte like 'PUB-%' or fonte like 'CST-%')
  and periodo >= to_char(current_date - interval '11 years', 'YYYY')
  and (fonte <> 'CUS-Combustiveis' or periodo >= to_char(current_date - interval '4 years', 'YYYY'));

create or replace view public.v_visitacao with (security_invoker = true) as
select fonte, folha, serie, periodo, valor::float as valor from public.series
where (fonte like 'VIS-%' or fonte like 'CLI-%') and periodo >= to_char(current_date - interval '4 years', 'YYYY');

grant select on public.v_habitacao, public.v_populacao, public.v_producao, public.v_sociedade, public.v_visitacao to anon, authenticated;
