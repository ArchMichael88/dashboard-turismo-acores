"""Dormidas e hóspedes no alojamento turístico: Açores, Madeira e Portugal, mensal, pela API do INE.

  0012088  Dormidas (N.º) por NUTS 2024 e segmento (hotelaria, AL, TER)
  0012089  Hóspedes (N.º) idem
  0012090  Proveitos totais (milhares de €) por NUTS 2024 e tipo -> gravados em €
  0012091  Proveitos de aposento (milhares de €) idem
Só o total dos segmentos. Escreve data/ine_nuts.csv (fonte INE-NUTS-Dormidas | INE-NUTS-Hospedes,
folha Total, serie Açores | Madeira | Portugal) e data/ine_nuts_manifest.json. Serve o separador KPI.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import requests

from ine_voos import API, meses_a_pedir, pedir, periodo

ROOT = Path(__file__).resolve().parent.parent
INDICADORES = {"0012088": "INE-NUTS-Dormidas", "0012089": "INE-NUTS-Hospedes",
               "0012090": "INE-NUTS-Proveitos", "0012091": "INE-NUTS-Proveitos-Aposento"}
FATOR = {"0012090": 1000, "0012091": 1000}  # o INE publica os proveitos em milhares de euros
REGIOES = {"PT": "Portugal", "20": "Açores", "30": "Madeira"}
DESDE = 2023


def main() -> int:
    s = requests.Session()
    s.headers["User-Agent"] = "dashboard-turismo-acores/1.0"
    linhas, manifest = [], {}
    for varcd, fonte in INDICADORES.items():
        n = 0
        for ym in meses_a_pedir():
            if int(ym[:4]) < DESDE:
                continue
            j = pedir(s, API.format(v=varcd) + f"&Dim1=S3A{ym}")
            if "Dados" not in j:
                continue
            manifest[fonte] = {"name": j.get("IndicadorDsg", varcd), "url": API.format(v=varcd),
                               "modified": j.get("DataUltimoAtualizacao")}
            for rot, regs in j["Dados"].items():
                per = periodo(rot)
                if not per:
                    continue
                for x in regs:
                    reg = REGIOES.get(x.get("geocod"))
                    if reg and x.get("dim_3") == "T" and x.get("valor") not in (None, ""):
                        linhas.append({"fonte": fonte, "folha": "Total", "serie": reg, "periodo": per,
                                       "valor": float(x["valor"]) * FATOR.get(varcd, 1)})
                        n += 1
        print(fonte, n, "linhas")
    if not linhas:
        print("INE sem dados por NUTS", file=sys.stderr)
        return 1
    with open(ROOT / "data" / "ine_nuts.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["fonte", "folha", "serie", "periodo", "valor"])
        w.writeheader()
        w.writerows(sorted(linhas, key=lambda r: (r["fonte"], r["serie"], r["periodo"])))
    (ROOT / "data" / "ine_nuts_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
