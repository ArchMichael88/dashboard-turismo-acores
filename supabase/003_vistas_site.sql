-- Vistas de leitura para o site público (as mesmas consultas do dashboard).
-- Correr uma vez no SQL Editor do Supabase. Respeitam o RLS (security_invoker) e só dão leitura ao anon.

create or replace view public.v_kpis with (security_invoker = true) as
with m(fonte, serie, tipologia, indicador) as (values
 ('HT-Dormidas-Ilha','Dormidas','Hotelaria','Dormidas'),
 ('AL-Dormidas-Ilha','Dormidas','Alojamento local','Dormidas'),
 ('TER','Dormidas','Turismo rural','Dormidas'),
 ('HT-Hospedes-Ilha','Hóspedes','Hotelaria','Hóspedes'),
 ('AL-Hospedes-Ilha','Hóspedes','Alojamento local','Hóspedes'),
 ('TER','Hóspedes','Turismo rural','Hóspedes'),
 ('HT-Proveitos-Custos','Proveitos Totais (€)','Hotelaria','Proveitos totais (€)'),
 ('TER','Proveitos Totais (€)','Turismo rural','Proveitos totais (€)'),
 ('HT-Cap-Taxas-Ocupacao','Taxa líquida ocupação-cama','Hotelaria','Ocupação-cama (%)'),
 ('AL-Cap-Taxas-Ocupacao','Taxa bruta ocupação-cama','Alojamento local','Ocupação-cama (%)'),
 ('TER','Taxa Ocupação-Cama','Turismo rural','Ocupação-cama (%)'),
 ('HT-Proveitos-Custos','RevPar (€)','Hotelaria','RevPAR (€)'),
 ('TER','RevPar (€)','Turismo rural','RevPAR (€)'),
 ('HT-Proveitos-Custos','ADR (€)','Hotelaria','ADR (€)'),
 ('TER','ADR (€)','Turismo rural','ADR (€)')),
b0 as (
 select m.tipologia, m.indicador, s.periodo, s.valor
 from public.series s join m on m.fonte = s.fonte and m.serie = s.serie
 where s.periodo ~ '^\d{4}-\d{2}$'),
tot as (
 select 'Total' as tipologia, indicador, periodo, sum(valor) as valor
 from b0 where indicador in ('Dormidas','Hóspedes')
 group by indicador, periodo having count(*) = 3),
b1 as (select * from b0 union all select * from tot),
estada as (
 select d.tipologia, 'Estada média (noites)' as indicador, d.periodo, d.valor / nullif(h.valor, 0) as valor
 from b1 d join b1 h on h.tipologia = d.tipologia and h.periodo = d.periodo and h.indicador = 'Hóspedes'
 where d.indicador = 'Dormidas'),
base as (
 select *, indicador in ('Dormidas','Hóspedes','Proveitos totais (€)') as aditivo from b1
 union all select *, false from estada)
, l as (select max(periodo) as p from base where tipologia = 'Hotelaria' and indicador = 'Dormidas'),
x as (
 select a.tipologia, a.indicador, a.aditivo, a.periodo, a.valor,
  (select b.valor from base b where b.tipologia = a.tipologia and b.indicador = a.indicador
     and b.periodo = (left(a.periodo,4)::int - 1)::text || right(a.periodo,3)) as homologo,
  case when a.aditivo then (select sum(b.valor) from base b where b.tipologia = a.tipologia and b.indicador = a.indicador
     and left(b.periodo,4) = left(a.periodo,4) and b.periodo <= a.periodo) end as acumulado,
  case when a.aditivo then (select sum(b.valor) from base b where b.tipologia = a.tipologia and b.indicador = a.indicador
     and left(b.periodo,4) = (left(a.periodo,4)::int - 1)::text and right(b.periodo,2) <= right(a.periodo,2)) end as acumulado_homologo
 from base a, l where a.periodo = l.p)
select tipologia, indicador, periodo, round(valor::numeric, 2)::float as valor, round(homologo::numeric, 2)::float as homologo,
 case when indicador like 'Ocupação%' then round((valor - homologo)::numeric, 1)::float
      else round(((valor / nullif(homologo,0) - 1) * 100)::numeric, 1)::float end as variacao,
 case when indicador like 'Ocupação%' then 'p.p.' else '%' end as unidade_variacao,
 round(acumulado::numeric)::float as acumulado, round(acumulado_homologo::numeric)::float as acumulado_homologo,
 round(((acumulado / nullif(acumulado_homologo,0) - 1) * 100)::numeric, 1)::float as variacao_acumulado
from x order by indicador, tipologia;

create or replace view public.v_turismo_mensal with (security_invoker = true) as
with m(fonte, serie, tipologia, indicador) as (values
 ('HT-Dormidas-Ilha','Dormidas','Hotelaria','Dormidas'),
 ('AL-Dormidas-Ilha','Dormidas','Alojamento local','Dormidas'),
 ('TER','Dormidas','Turismo rural','Dormidas'),
 ('HT-Hospedes-Ilha','Hóspedes','Hotelaria','Hóspedes'),
 ('AL-Hospedes-Ilha','Hóspedes','Alojamento local','Hóspedes'),
 ('TER','Hóspedes','Turismo rural','Hóspedes'),
 ('HT-Proveitos-Custos','Proveitos Totais (€)','Hotelaria','Proveitos totais (€)'),
 ('TER','Proveitos Totais (€)','Turismo rural','Proveitos totais (€)'),
 ('HT-Cap-Taxas-Ocupacao','Taxa líquida ocupação-cama','Hotelaria','Ocupação-cama (%)'),
 ('AL-Cap-Taxas-Ocupacao','Taxa bruta ocupação-cama','Alojamento local','Ocupação-cama (%)'),
 ('TER','Taxa Ocupação-Cama','Turismo rural','Ocupação-cama (%)'),
 ('HT-Proveitos-Custos','RevPar (€)','Hotelaria','RevPAR (€)'),
 ('TER','RevPar (€)','Turismo rural','RevPAR (€)'),
 ('HT-Proveitos-Custos','ADR (€)','Hotelaria','ADR (€)'),
 ('TER','ADR (€)','Turismo rural','ADR (€)')),
b0 as (
 select m.tipologia, m.indicador, s.periodo, s.valor
 from public.series s join m on m.fonte = s.fonte and m.serie = s.serie
 where s.periodo ~ '^\d{4}-\d{2}$'),
tot as (
 select 'Total' as tipologia, indicador, periodo, sum(valor) as valor
 from b0 where indicador in ('Dormidas','Hóspedes')
 group by indicador, periodo having count(*) = 3),
b1 as (select * from b0 union all select * from tot),
estada as (
 select d.tipologia, 'Estada média (noites)' as indicador, d.periodo, d.valor / nullif(h.valor, 0) as valor
 from b1 d join b1 h on h.tipologia = d.tipologia and h.periodo = d.periodo and h.indicador = 'Hóspedes'
 where d.indicador = 'Dormidas'),
base as (
 select *, indicador in ('Dormidas','Hóspedes','Proveitos totais (€)') as aditivo from b1
 union all select *, false from estada)
select tipologia, indicador, periodo, round(valor::numeric, 2)::float as valor
from base order by indicador, tipologia, periodo;

create or replace view public.v_ilhas with (security_invoker = true) as
with s as (
 select s.serie as ilha, s.periodo, sum(s.valor) as valor
 from public.series s
 where s.fonte in ('HT-Dormidas-Ilha','AL-Dormidas-Ilha') and s.serie <> 'Dormidas' and s.periodo ~ '^\d{4}-\d{2}$'
 group by s.serie, s.periodo having count(*) = 2),
l as (select max(periodo) as p from s),
x as (
 select s.ilha, s.periodo, s.valor,
  (select b.valor from s b where b.ilha = s.ilha and b.periodo = (left(s.periodo,4)::int - 1)::text || right(s.periodo,3)) as homologo,
  (select sum(b.valor) from s b where b.ilha = s.ilha and left(b.periodo,4) = left(s.periodo,4) and b.periodo <= s.periodo) as acumulado,
  (select sum(b.valor) from s b where b.ilha = s.ilha and left(b.periodo,4) = (left(s.periodo,4)::int - 1)::text and right(b.periodo,2) <= right(s.periodo,2)) as acumulado_homologo
 from s, l where s.periodo = l.p)
select ilha, periodo, valor::float as dormidas, homologo::float as dormidas_homologo,
 round(((valor / nullif(homologo,0) - 1) * 100)::numeric, 1)::float as variacao,
 acumulado::float as acumulado, acumulado_homologo::float as acumulado_homologo,
 round(((acumulado / nullif(acumulado_homologo,0) - 1) * 100)::numeric, 1)::float as variacao_acumulado,
 round((acumulado / sum(acumulado) over () * 100)::numeric, 1)::float as quota_acumulado
from x order by acumulado desc;

create or replace view public.v_mercados with (security_invoker = true) as
with s as (
 select case serie when 'Dormidas - Residentes em Portugal' then 'Portugal' else serie end as mercado, periodo, valor
 from public.series
 where fonte = 'HT-TER-AL-Dormidas-PR-Total' and periodo ~ '^\d{4}-\d{2}$'
   and serie not in ('Dormidas', 'Dormidas - Residentes no Estrangeiro')),
l as (select max(periodo) as p from s),
x as (
 select s.mercado, s.periodo, s.valor,
  (select b.valor from s b where b.mercado = s.mercado and b.periodo = (left(s.periodo,4)::int - 1)::text || right(s.periodo,3)) as homologo,
  (select sum(b.valor) from s b where b.mercado = s.mercado and left(b.periodo,4) = left(s.periodo,4) and b.periodo <= s.periodo) as acumulado,
  (select sum(b.valor) from s b where b.mercado = s.mercado and left(b.periodo,4) = (left(s.periodo,4)::int - 1)::text and right(b.periodo,2) <= right(s.periodo,2)) as acumulado_homologo
 from s, l where s.periodo = l.p)
select mercado, periodo, valor::float as dormidas, homologo::float as dormidas_homologo,
 round(((valor / nullif(homologo,0) - 1) * 100)::numeric, 1)::float as variacao,
 acumulado::float as acumulado, acumulado_homologo::float as acumulado_homologo,
 round(((acumulado / nullif(acumulado_homologo,0) - 1) * 100)::numeric, 1)::float as variacao_acumulado,
 round((acumulado / sum(acumulado) over () * 100)::numeric, 1)::float as quota_acumulado
from x order by acumulado desc;

create or replace view public.v_mercados_mensal with (security_invoker = true) as
select case serie when 'Dormidas - Residentes em Portugal' then 'Portugal'
                  when 'Dormidas - Residentes no Estrangeiro' then 'Estrangeiro (total)'
                  when 'Dormidas' then 'Todos os mercados' else serie end as mercado,
 periodo, valor::float as dormidas
from public.series
where fonte = 'HT-TER-AL-Dormidas-PR-Total' and periodo ~ '^\d{4}-\d{2}$'
order by mercado, periodo;

create or replace view public.v_voos with (security_invoker = true) as
select case fonte when 'TR-INE-Embarcados' then 'Embarcados' else 'Desembarcados' end as sentido,
 folha as natureza, serie as ilha, periodo, valor::float as passageiros
from public.series
where fonte in ('TR-INE-Embarcados', 'TR-INE-Desembarcados')
  and periodo >= to_char(current_date - interval '4 years', 'YYYY') || '-01'
  and (serie = 'Açores' or folha = 'Total')
order by sentido, natureza, ilha, periodo;

create or replace view public.v_atualizacao with (security_invoker = true) as
select to_char((select max(fim) from public.execucoes) at time zone 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"') as ultima_recolha,
 (select max(periodo) from public.series where fonte = 'HT-Dormidas-Ilha') as ultimo_mes_turismo;

grant select on public.v_kpis, public.v_turismo_mensal, public.v_ilhas, public.v_mercados, public.v_mercados_mensal, public.v_voos, public.v_atualizacao to anon, authenticated;
