"""Diagnóstico: metadados e um mês de indicadores candidatos da API do INE."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "data" / "sondagem" / "ine2"
META = "https://www.ine.pt/ine/json_indicador/pindicaMeta.jsp?varcd={v}&lang=PT"
API = "https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={v}&Dim1=S3A202609&lang=PT"
CANDIDATOS = ["0012088", "0010735", "0010415", "0009808", "0009181", "0009182", "0009183", "0009184",
              "0009185", "0009186", "0009187", "0009188", "0009189", "0009190", "0009191", "0009192",
              "0012082", "0012083", "0012084", "0012085", "0012086", "0012087", "0012089", "0012090",
              "0012091", "0012092", "0012093", "0012094", "0012095"]
s = requests.Session()
s.headers["User-Agent"] = "dashboard-turismo-acores/1.0"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    resumo = []
    for v in CANDIDATOS:
        item = {"varcd": v}
        try:
            m = s.get(META.format(v=v), timeout=60)
            (OUT / f"{v}_meta.json").write_text(m.text[:200000])
            mj = m.json()[0]
            item["titulo"] = mj.get("IndicadorNome") or mj.get("IndicadorDsg")
            item["periodicidade"] = mj.get("Periodic")
            item["ultimo"] = mj.get("UltimoPref")
            item["dims"] = [{k: d.get(k) for k in ("dim_num", "abrv", "versao")} for d in mj.get("Dimensoes", {}).get("Descricao_Dim", [])]
        except Exception as e:  # noqa: BLE001
            item["erro_meta"] = str(e)
        try:
            r = s.get(API.format(v=v), timeout=90)
            (OUT / f"{v}.json").write_text(r.text[:300000])
            j = r.json()[0]
            dados = j.get("Dados", {})
            linhas = [x for k in dados for x in dados[k]]
            item["titulo"] = item.get("titulo") or j.get("IndicadorDsg")
            item["n"] = len(linhas)
            item["exemplo"] = linhas[:3]
            item["acores"] = [x for x in linhas if "çores" in json.dumps(x, ensure_ascii=False)][:30]
            item["madeira"] = [x for x in linhas if "Madeira" in json.dumps(x, ensure_ascii=False)][:5]
            item["portugal"] = [x for x in linhas if x.get("geocod") in ("PT", "1")][:5]
        except Exception as e:  # noqa: BLE001
            item["erro"] = str(e)
        resumo.append(item)
    (OUT / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
