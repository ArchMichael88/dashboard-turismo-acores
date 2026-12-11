"""Diagnóstico: procura na API do INE os indicadores mensais de passageiros nos aeroportos."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parent.parent / "data" / "sondagem"
API = "https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={v}&Dim1=S3A202609&lang=PT"
s = requests.Session()
s.headers["User-Agent"] = "dashboard-turismo-acores/1.0"


def titulo(v: str) -> str:
    try:
        j = s.get(API.format(v=v), timeout=40).json()
        d = j[0]
        if "Sucesso" in d and "Falso" in d["Sucesso"]:
            return ""
        return f"{d.get('IndicadorDsc','?')} | {d.get('UltimoPref','')}"
    except Exception as e:  # noqa: BLE001
        return f"ERRO {e}"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    linhas = []
    # 1) catálogo completo (pode ser grande): procurar "aeroporto"
    try:
        r = s.get("https://www.ine.pt/ine/xml_indic.jsp?opc=3&lang=PT", timeout=(20, 240), stream=True)
        buf = r.content.decode("utf-8", errors="replace")
        print("catalogo", r.status_code, len(buf))
        for bloco in re.findall(r"<indicator[\s\S]*?</indicator>", buf):
            if re.search(r"aeroporto|aéreo", bloco, re.I):
                cod = re.search(r"<varcd>(.*?)</varcd>", bloco)
                tit = re.search(r"<title>(.*?)</title>", bloco)
                per = re.search(r"<periodicity>(.*?)</periodicity>", bloco)
                linhas.append(f"CAT\t{cod.group(1) if cod else '?'}\t{per.group(1) if per else ''}\t{tit.group(1) if tit else ''}")
        if not linhas:
            (OUT / "ine_catalogo_inicio.txt").write_text(buf[:20000])
    except Exception as e:  # noqa: BLE001
        linhas.append(f"CAT ERRO {e}")
    # 2) varrer códigos à volta de 0010104 (embarcados por continente, mensal)
    for n in range(10085, 10125):
        v = f"{n:07d}"
        t = titulo(v)
        if t:
            linhas.append(f"SCAN\t{v}\t{t}")
            print(v, t)
    (OUT / "ine_aeroportos.txt").write_text("\n".join(linhas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
