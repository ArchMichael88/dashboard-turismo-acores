"""Diagnóstico: inventário dos ficheiros de dados publicados pelo SREA (listagens de /wp-content/uploads/)
e das páginas de temas do site, para propor novos separadores. Escreve data/sondagem/srea/."""
from __future__ import annotations

import collections
import datetime as dt
import json
import re
import sys
from pathlib import Path

import requests

BASE = "https://srea.azores.gov.pt/wp-content/uploads/"
OUT = Path(__file__).resolve().parent.parent / "data" / "sondagem" / "srea"
s = requests.Session()
s.headers["User-Agent"] = "dashboard-turismo-acores/1.0"
DADOS = re.compile(r"\.(xlsx?|csv|ods|zip|pdf)$", re.I)


def listar(url: str) -> list[tuple[str, str, str]]:
    r = s.get(url, timeout=60)
    if r.status_code != 200:
        return []
    out = []
    for m in re.finditer(r'<a href="([^"?/][^"]*)">[^<]*</a>\s*</td>\s*<td[^>]*>\s*([\d-]+ [\d:]+)?\s*</td>\s*<td[^>]*>\s*([\d.]+[KMG]?|-)?', r.text):
        out.append((m.group(1), m.group(2) or "", m.group(3) or ""))
    if not out:  # formato de listagem diferente
        out = [(h, "", "") for h in re.findall(r'href="([^"?/][^"]*)"', r.text)]
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    hoje = dt.date.today()
    ficheiros = []
    for ano in range(hoje.year - 1, hoje.year + 1):
        for mes in range(1, 13):
            if (ano, mes) > (hoje.year, hoje.month):
                break
            pasta = f"{ano}/{mes:02d}/"
            for nome, data, tam in listar(BASE + pasta):
                nome = requests.utils.unquote(nome)
                if DADOS.search(nome):
                    ficheiros.append({"pasta": pasta, "nome": nome, "data": data, "tamanho": tam})
    # nome "base" (sem sufixos -1, -2 e sem datas) para ver o que é republicado todos os meses
    def base(n: str) -> str:
        n = re.sub(r"\.(xlsx?|csv|ods|zip|pdf)$", "", n, flags=re.I)
        n = re.sub(r"-\d$", "", n)
        n = re.sub(r"(19|20)\d{2}", "AAAA", n)
        n = re.sub(r"_(0[1-9]|1[0-2])_", "_MM_", n)
        return n
    grupos = collections.defaultdict(list)
    for f in ficheiros:
        grupos[base(f["nome"])].append(f["pasta"])
    resumo = sorted(({"base": k, "meses": len(set(v)), "ultima": max(v), "exemplo": next(f["nome"] for f in ficheiros if base(f["nome"]) == k)}
                     for k, v in grupos.items()), key=lambda x: (-x["meses"], x["base"]))
    (OUT / "ficheiros.json").write_text(json.dumps(ficheiros, ensure_ascii=False, indent=0))
    (OUT / "resumo.txt").write_text("\n".join(f"{x['meses']:>3} meses | última {x['ultima']} | {x['exemplo']}" for x in resumo))
    # páginas do site (menu de temas)
    try:
        r = s.get("https://srea.azores.gov.pt/", timeout=60)
        links = sorted(set(re.findall(r'href="(https://srea\.azores\.gov\.pt/[^"#?]+)"', r.text)))
        (OUT / "paginas.txt").write_text("\n".join(links))
    except requests.RequestException as e:
        (OUT / "paginas.txt").write_text(f"erro: {e}")
    print(len(ficheiros), "ficheiros;", len(resumo), "séries de ficheiros")
    return 0


if __name__ == "__main__":
    sys.exit(main())
