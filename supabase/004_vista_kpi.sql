-- Separador KPI: uma só vista, em formato longo (fonte, folha, serie, periodo, valor); as contas fazem-se no site.
-- Inclui capacidade/ocupação, proveitos, hóspedes e dormidas por mercado, hóspedes por ilha,
-- aterragens (INE), comparação com Madeira e país (INE, fontes INE-NUTS-*) e o calendário de divulgações do SREA.
create or replace view public.v_kpi_series with (security_invoker = true) as
select fonte, folha, serie, periodo, valor::float as valor
from public.series
where (
    fonte in ('HT-Cap-Taxas-Ocupacao', 'AL-Cap-Taxas-Ocupacao', 'HT-Proveitos-Custos', 'TER',
              'HT-Hospedes-PR-Total', 'AL-Hospedes-PR-Total', 'HT-Dormidas-PR-Total', 'AL-Dormidas-PR-Total',
              'HT-Hospedes-Ilha', 'AL-Hospedes-Ilha')
    or fonte like 'INE-NUTS-%'
    or (fonte = 'TR-INE-Aterragens' and folha = 'Total')
  )
  and periodo >= to_char(current_date - interval '4 years', 'YYYY') || '-01'
union all
select fonte, folha, serie, periodo, valor::float
from public.series
where fonte = 'CAL-SREA' and periodo >= to_char(current_date - interval '45 days', 'YYYY-MM-DD');

grant select on public.v_kpi_series to anon, authenticated;
