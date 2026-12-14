"""Passageiros aéreos nos aeroportos dos Açores, mensal, pela API do INE.

São os mesmos dados que o SREA divulga (Inquérito aos aeroportos e aeródromos,
com base na ANA, ACL e SATA Gestão de Aeródromos), lidos diretamente da API do INE:
  0000861  Passageiros embarcados  (aeroporto × tipo de tráfego × natureza do tráfego, mensal)
  0000862  Passageiros desembarcados (idem)
  0000865  Aeronaves aterradas (idem) -> separador KPI

Escreve data/voos.csv (fonte, folha, serie, periodo, valor) e data/voos_manifest.json:
  fonte  = TR-INE-Embarcados | TR-INE-Desembarcados | TR-INE-Aterragens
  folha  = natureza do tráfego: Total | Interior (inter-ilhas) | Territorial | Internacional
  serie  = ilha do aeroporto (Total Açores = soma dos 9 aeroportos)
Só tráfego "Total" (regular + não regular).
"""
from __future__ import annotations

import csv
import datetime as dt
import os
import json
import sys
from pathlib import Path

import time

import requests

ROOT = Path(__file__).resolve().parent.parent
API = "https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={v}&lang=PT"
INDICADORES = {"0000861": "TR-INE-Embarcados", "0000862": "TR-INE-Desembarcados", "0000865": "TR-INE-Aterragens"}
OPCIONAIS = {"0000865"}            # se falhar, os passageiros gravam-se na mesma
DESDE_IND = {"0000865": 2022}      # aterragens: só o necessário para o separador KPI
AEROPORTOS = {  # código ICAO -> ilha
    "LPPD": "São Miguel", "LPLA": "Terceira", "LPHR": "Faial", "LPPI": "Pico", "LPSJ": "São Jorge",
    "LPGR": "Graciosa", "LPPO": "Santa Maria", "LPFL": "Flores", "LPCR": "Corvo",
}
MESES = {m: i + 1 for i, m in enumerate(["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
                                          "agosto", "setembro", "outubro", "novembro", "dezembro"])}
DESDE = 2018
# O INE recusa a série inteira ("excede o limite de linhas"): pede-se mês a mês.
# Histórico completo à segunda-feira ou quando corre à mão; nos outros dias só os últimos 15 meses (revisões).


def periodo(rotulo: str) -> str | None:
    p = rotulo.strip().lower().split(" de ")
    if len(p) == 2 and p[0] in MESES and p[1].isdigit():
        return f"{p[1]}-{MESES[p[0]]:02d}"
    return None


def meses_a_pedir() -> list[str]:
    hoje = dt.date.today()
    completo = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch" or hoje.weekday() == 0 or os.environ.get("INE_COMPLETO")
    a, m = (DESDE, 1) if completo else ((hoje.year * 12 + hoje.month - 1 - 15) // 12, (hoje.year * 12 + hoje.month - 1 - 15) % 12 + 1)
    out = []
    while (a, m) <= (hoje.year, hoje.month):
        out.append(f"{a}{m:02d}")
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return out


def pedir(s: requests.Session, url: str) -> dict:
    """GET com pausa entre pedidos e novas tentativas quando o INE limita (429) ou falha (5xx)."""
    for espera in (0, 5, 15, 30, 60, 90):
        time.sleep(espera or 0.4)
        try:
            r = s.get(url, timeout=(20, 120))
        except requests.RequestException:
            continue
        if r.status_code == 429 or r.status_code >= 500:
            continue
        r.raise_for_status()
        return r.json()[0]
    raise RuntimeError(f"INE indisponível: {url}")


def main() -> int:
    s = requests.Session()
    s.headers["User-Agent"] = "dashboard-turismo-acores/1.0"
    linhas, manifest = [], {}
    for varcd, fonte in INDICADORES.items():
        totais: dict[tuple[str, str], float] = {}
        dados: dict[str, list] = {}
        try:
            for ym in meses_a_pedir():
                if int(ym[:4]) < DESDE_IND.get(varcd, DESDE):
                    continue
                j = pedir(s, API.format(v=varcd) + f"&Dim1=S3A{ym}")
                if "Dados" not in j:
                    continue  # mês ainda não publicado
                dados.update(j["Dados"])
                manifest[fonte] = {"name": j.get("IndicadorDsg", varcd), "url": API.format(v=varcd),
                                   "modified": j.get("DataUltimoAtualizacao")}
        except RuntimeError as e:
            if varcd not in OPCIONAIS:
                raise
            print("AVISO:", e, "- sigo sem", fonte, file=sys.stderr)
            manifest.pop(fonte, None)
            continue
        if not dados:
            print("INE sem dados para", varcd, file=sys.stderr)
            if varcd in OPCIONAIS:
                continue
            return 1
        for rot, regs in dados.items():
            per = periodo(rot)
            if not per or int(per[:4]) < DESDE:
                continue
            for x in regs:
                ilha = AEROPORTOS.get(x.get("geocod"))
                if not ilha or x.get("dim_3") != "T" or "valor" not in x:
                    continue
                folha = x["dim_4_t"]
                v = float(x["valor"])
                linhas.append({"fonte": fonte, "folha": folha, "serie": ilha, "periodo": per, "valor": v})
                totais[(folha, per)] = totais.get((folha, per), 0) + v
        for (folha, per), v in totais.items():
            linhas.append({"fonte": fonte, "folha": folha, "serie": "Açores", "periodo": per, "valor": v})
        ult = max(p for _, p in totais)
        print(fonte, "último mês", ult, "total Açores", totais.get(("Total", ult)),
              "| nov 2025:", totais.get(("Total", "2025-11")))
    out = ROOT / "data"
    with open(out / "voos.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["fonte", "folha", "serie", "periodo", "valor"])
        w.writeheader()
        w.writerows(sorted(linhas, key=lambda r: (r["fonte"], r["folha"], r["serie"], r["periodo"])))
    (out / "voos_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print(len(linhas), "linhas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
