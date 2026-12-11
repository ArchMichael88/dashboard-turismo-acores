"""Envia data/series.csv e data/manifest.json para o Supabase através da função ingest_series.

Usa só a chave pública (anon) + um token próprio guardado como secret do GitHub;
a função na base de dados valida o token. Assim não é preciso a service_role key.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
URL = os.environ["SUPABASE_URL"].rstrip("/")
KEY = os.environ["SUPABASE_ANON_KEY"]
TOKEN = os.environ["INGEST_TOKEN"]
HEADERS = {"apikey": KEY, "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"}
BATCH = 5000


def rpc(fn: str, payload: dict) -> None:
    r = requests.post(f"{URL}/rest/v1/rpc/{fn}", headers=HEADERS, json=payload, timeout=120)
    if r.status_code >= 300:
        print(r.status_code, r.text[:500], file=sys.stderr)
        r.raise_for_status()


def main() -> int:
    # Uso: load_supabase.py [series.csv manifest.json]  (por omissão, os ficheiros do SREA)
    csv_path = Path(sys.argv[1]) if len(sys.argv) > 2 else ROOT / "data" / "series.csv"
    man_path = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "manifest.json"
    with open(csv_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["valor"] = float(r["valor"])
    fontes = sorted({r["fonte"] for r in rows})
    manifest = json.loads(man_path.read_text())

    rpc("ingest_begin", {"p_token": TOKEN, "p_fontes": fontes, "p_manifest": manifest})
    for i in range(0, len(rows), BATCH):
        rpc("ingest_series", {"p_token": TOKEN, "p_rows": rows[i:i + BATCH]})
        print(f"enviados {min(i + BATCH, len(rows))}/{len(rows)}")
    rpc("ingest_end", {"p_token": TOKEN})
    return 0


if __name__ == "__main__":
    sys.exit(main())
