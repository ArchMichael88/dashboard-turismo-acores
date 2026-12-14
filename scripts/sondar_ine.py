"""Diagnóstico: títulos de indicadores do INE numa gama de códigos (metadados) e um mês dos que interessam."""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "data" / "sondagem" / "ine3"
META = "https://www.ine.pt/ine/json_indicador/pindicaMeta.jsp?varcd={v}&lang=PT"
API = "https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={v}&Dim1=S3A202609&lang=PT"
s = requests.Session()
s.headers["User-Agent"] = "dashboard-turismo-acores/1.0"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    linhas, res = [], []
    for n in list(range(12096, 12141)) + list(range(10736, 10760)):
        v = f"{n:07d}"
        time.sleep(0.5)
        try:
            mj = s.get(META.format(v=v), timeout=60).json()[0]
            t = mj.get("IndicadorNome") or mj.get("IndicadorDsg") or ""
        except Exception as e:  # noqa: BLE001
            t = f"erro {e}"
        linhas.append(f"{v} | {t}")
        if re.search(r"(RevPAR|quarto|Proveitos|Taxa l[íi]quida de ocupa|Estada)", t, re.I) and "Mensal" in t:
            try:
                j = s.get(API.format(v=v), timeout=90).json()[0]
                rows = [x for k in j.get("Dados", {}) for x in j["Dados"][k]]
                res.append({"varcd": v, "titulo": t, "amostra": [x for x in rows if x.get("geocod") in ("PT", "20", "30")][:12]})
            except Exception as e:  # noqa: BLE001
                res.append({"varcd": v, "titulo": t, "erro": str(e)})
    (OUT / "titulos.txt").write_text("\n".join(linhas))
    (OUT / "candidatos.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
