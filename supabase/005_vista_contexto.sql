-- Separador Economia: contexto económico (fontes CTX-*), formato longo; as contas fazem-se no site.
create or replace view public.v_contexto with (security_invoker = true) as
select fonte, folha, serie, periodo, valor::float as valor
from public.series
where fonte like 'CTX-%'
  and periodo >= to_char(current_date - interval '5 years', 'YYYY');

grant select on public.v_contexto to anon, authenticated;
