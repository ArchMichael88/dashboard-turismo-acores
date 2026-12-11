"""Diagnóstico: descarrega um mês de cada indicador candidato da API do INE (passageiros nos aeroportos)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "data" / "sondagem" / "ine"
API = "https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={v}&Dim1=S3A202609&lang=PT"
s = requests.Session()
s.headers["User-Agent"] = "dashboard-turismo-acores/1.0"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    resumo = []
    for v in ["0000860", "0000861", "0000862", "0000863", "0000864", "0000865", "0000866", "0000867",
              "0010098", "0010099", "0010100", "0010101", "0010102", "0010103", "0010104"]:
        try:
            r = s.get(API.format(v=v), timeout=60)
            (OUT / f"{v}.json").write_text(r.text[:300000])
            j = r.json()[0]
            dados = j.get("Dados", {})
            linhas = [x for k in dados for x in dados[k]]
            acores = [x for x in linhas if "çores" in json.dumps(x, ensure_ascii=False) or "Ponta Delgada" in json.dumps(x, ensure_ascii=False)]
            resumo.append({"varcd": v, "titulo": j.get("IndicadorDsg"), "ultimo": j.get("UltimoPref"),
                           "n": len(linhas), "exemplo": linhas[:2], "acores": acores[:40]})
        except Exception as e:  # noqa: BLE001
            resumo.append({"varcd": v, "erro": str(e)})
    (OUT / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
