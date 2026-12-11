# Dashboard de turismo dos Açores

Recolha automática dos dados estatísticos do SREA (hotelaria, alojamento local, turismo rural e transportes).

- `.github/workflows/atualizar-dados.yml`: corre todas as segundas e nos dias típicos de publicação; também à mão em *Actions > Atualizar dados SREA > Run workflow*.
- `scripts/fetch_srea.py`: lê as listagens públicas `wp-content/uploads/AAAA/MM/` e descarrega a versão mais recente de cada ficheiro.
- `scripts/dump_sheets.py` e `scripts/parse_series.py`: convertem as folhas em séries (`data/series.csv`).
- `scripts/load_supabase.py`: grava no Supabase (tabelas `series`, `ficheiros`, `execucoes`).
- `supabase/001_schema.sql`: esquema da base de dados.

Configuração no GitHub (Settings > Secrets and variables > Actions):
- secret `INGEST_TOKEN` (o URL e a chave pública do Supabase estão no próprio workflow)
