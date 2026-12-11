"""Sonda o servidor de relatórios do SREA (SSRS) e guarda o que encontra em data/sondagem/.

Uso único/diagnóstico: lista os relatórios de /Quadros e tenta exportar
EmbarquePassageirosAereos (e outros de transportes/turismo) em CSV e XML.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import requests

BASE = "https://reports-estatistica.azores.gov.pt/ReportServer"
OUT = Path(__file__).resolve().parent.parent / "data" / "sondagem"
s = requests.Session()
s.headers["User-Agent"] = "Mozilla/5.0 (compatible; dashboard-turismo-acores/1.0)"


def get(name: str, url: str) -> str:
    try:
        r = s.get(url, timeout=90)
        txt = r.content.decode("utf-8-sig", errors="replace")
        (OUT / name).write_text(f"# {r.status_code} {url}\n{txt[:400000]}")
        print(name, r.status_code, len(r.content))
        return txt if r.ok else ""
    except requests.RequestException as e:
        (OUT / name).write_text(f"# ERRO {url}\n{e}")
        print(name, "ERRO", e)
        return ""


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    # INE (API pública): passageiros desembarcados/embarcados por aeroporto, mensal
    cat = get("ine_catalogo.xml", "https://www.ine.pt/ine/xml_indic.jsp?opc=3&lang=PT")
    hits = []
    for bloco in re.findall(r"<indicator[\s\S]*?</indicator>", cat):
        if re.search(r"aeroporto", bloco, re.I):
            cod = re.search(r"<varcd>(.*?)</varcd>", bloco)
            tit = re.search(r"<title>(.*?)</title>", bloco)
            hits.append(f"{cod.group(1) if cod else '?'}\t{tit.group(1) if tit else bloco[:200]}")
    (OUT / "ine_aeroportos.txt").write_text("\n".join(hits))
    print(len(hits), "indicadores INE com aeroporto")
    for v in ("0002485", "0002484"):
        get(f"ine_{v}_meta.json", f"https://www.ine.pt/ine/json_indicador/pindica.jsp?op=1&varcd={v}&lang=PT")
        get(f"ine_{v}_dados.json", f"https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={v}&Dim1=S3A202609&lang=PT")
        get(f"ine_{v}_tudo.json", f"https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={v}&lang=PT")
    root = get("raiz.html", f"{BASE}?/&rs:Command=ListChildren")
    quadros = get("quadros.html", f"{BASE}?%2fQuadros&rs:Command=ListChildren")
    nomes = sorted(set(re.findall(r"%2fQuadros%2f([A-Za-z0-9_%\-\.]+)", quadros)))
    (OUT / "relatorios.txt").write_text("\n".join(nomes))
    alvo = [n for n in nomes if re.search(r"(aere|aéreo|voo|passag|aeropor|desembar|embar|turis|hotel|dormid)", n, re.I)]
    if "EmbarquePassageirosAereos" not in alvo:
        alvo.insert(0, "EmbarquePassageirosAereos")
    for n in alvo[:15]:
        get(f"{n}.viewer.html", f"{BASE}/Pages/ReportViewer.aspx?%2fQuadros%2f{n}")
        get(f"{n}.csv", f"{BASE}?%2fQuadros%2f{n}&rs:Command=Render&rs:Format=CSV")
        get(f"{n}.xml", f"{BASE}?%2fQuadros%2f{n}&rs:Command=Render&rs:Format=XML")
    return 0


if __name__ == "__main__":
    sys.exit(main())
