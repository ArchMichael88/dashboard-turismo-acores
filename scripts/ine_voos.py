"""Passageiros aéreos nos aeroportos dos Açores, mensal, pela API do INE.

São os mesmos dados que o SREA divulga (Inquérito aos aeroportos e aeródromos,
com base na ANA, ACL e SATA Gestão de Aeródromos), lidos diretamente da API do INE:
  0000861  Passageiros embarcados  (aeroporto × tipo de tráfego × natureza do tráfego, mensal)
  0000862  Passageiros desembarcados (idem)

Escreve data/voos.csv (fonte, folha, serie, periodo, valor) e data/voos_manifest.json:
  fonte  = TR-INE-Embarcados | TR-INE-Desembarcados
  folha  = natureza do tráfego: Total | Interior (inter-ilhas) | Territorial | Internacional
  serie  = ilha do aeroporto (Total Açores = soma dos 9 aeroportos)
Só tráfego "Total" (regular + não regular).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
API = "https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={v}&lang=PT"
INDICADORES = {"0000861": "TR-INE-Embarcados", "0000862": "TR-INE-Desembarcados"}
AEROPORTOS = {  # código ICAO -> ilha
    "LPPD": "São Miguel", "LPLA": "Terceira", "LPHR": "Faial", "LPPI": "Pico", "LPSJ": "São Jorge",
    "LPGR": "Graciosa", "LPPO": "Santa Maria", "LPFL": "Flores", "LPCR": "Corvo",
}
MESES = {m: i + 1 for i, m in enumerate(["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
                                          "agosto", "setembro", "outubro", "novembro", "dezembro"])}
DESDE = 2015


def periodo(rotulo: str) -> str | None:
    p = rotulo.strip().lower().split(" de ")
    if len(p) == 2 and p[0] in MESES and p[1].isdigit():
        return f"{p[1]}-{MESES[p[0]]:02d}"
    return None


def main() -> int:
    s = requests.Session()
    s.headers["User-Agent"] = "dashboard-turismo-acores/1.0"
    linhas, manifest = [], {}
    for varcd, fonte in INDICADORES.items():
        r = s.get(API.format(v=varcd), timeout=(20, 300))
        r.raise_for_status()
        j = r.json()[0]
        if "Dados" not in j:
            print("INE sem dados para", varcd, json.dumps(j)[:300], file=sys.stderr)
            return 1
        manifest[fonte] = {"name": j.get("IndicadorDsg", varcd), "url": API.format(v=varcd),
                           "modified": j.get("DataUltimoAtualizacao")}
        totais: dict[tuple[str, str], float] = {}
        for rot, regs in j["Dados"].items():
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
