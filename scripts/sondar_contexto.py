"""Diagnóstico para o separador Contexto económico e para a comparação de receita no KPI.

1) SREA: descarrega a versão mais recente de IAE, ICP, IPC, TPA e Emprego (a partir de data/catalog.json)
   e despeja a estrutura das folhas (primeiras linhas) em data/sondagem/contexto/.
2) INE: procura no catálogo de indicadores os de proveitos/RevPAR/ADR por NUTS e os de IPC/emprego/desemprego
   com Açores, e descarrega um período de cada candidato.
"""
from __future__ import annotations

import io
import json
import re
import sys
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sondagem" / "contexto"
s = requests.Session()
s.headers["User-Agent"] = "Mozilla/5.0 (compatible; dashboard-turismo-acores/1.0)"
SREA = {
    "IAE": r"Serie-longa-IAE.*\.xlsx$",
    "ICP": r"ICP.*SerieLonga.*\.xls$",
    "IPC": r"IPC-Base-2025-.-Serie-Longa.*\.xlsx$",
    "IPC-quadros": r"IPC-Base-2025-.-Quadros-da-Publicacao.*\.xlsx$",
    "TPA-valor": r"Operacoes-em-TPA-e-CA-valor-serie.*\.xlsx$",
    "TPA-numero": r"Operacoes-em-TPA-e-CA-numero-serie.*\.xlsx$",
    "Emprego": r"T_\d{4}_Quadros_Publicacao_IE_SREA.*\.xlsx$",
}
INE_RE = re.compile(r"(RevPAR|Rendimento m[ée]dio por quarto|Proveitos (totais|de aposento).*NUTS - 2024.*Mensal|"
                    r"[ÍI]ndice de pre[çc]os no consumidor.*(NUTS|Regi)|Taxa de desemprego.*NUTS.*Trimestral|"
                    r"Popula[çc][ãa]o empregada.*NUTS.*Trimestral|Taxa de varia[çc][ãa]o.*pre[çc]os no consumidor.*NUTS)", re.I)


def dump(nome: str, conteudo: bytes, ext: str) -> str:
    out = []
    try:
        folhas = pd.read_excel(io.BytesIO(conteudo), sheet_name=None, header=None, engine="xlrd" if ext == "xls" else None)
    except Exception as e:  # noqa: BLE001
        return f"ERRO a ler: {e}"
    for fn, df in folhas.items():
        out.append(f"=== folha '{fn}' {df.shape}")
        out.append(df.iloc[:45, :16].to_string(max_colwidth=38))
        if len(df) > 45:
            out.append("... últimas linhas:")
            out.append(df.iloc[-6:, :16].to_string(max_colwidth=38))
    return "\n".join(out)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    cat = json.loads((ROOT / "data" / "catalog.json").read_text())
    cat.sort(key=lambda f: (f["modified"], f["name"]), reverse=True)
    escolhidos = {}
    for k, pat in SREA.items():
        f = next((f for f in cat if re.search(pat, f["name"], re.I)), None)
        if not f:
            (OUT / f"{k}.txt").write_text("sem ficheiro no catálogo")
            continue
        escolhidos[k] = f
        r = s.get(f["url"], timeout=120)
        txt = f"# {f['url']} ({f['modified']})\n" + (dump(k, r.content, f["name"].rsplit('.', 1)[1].lower()) if r.ok else f"HTTP {r.status_code}")
        (OUT / f"{k}.txt").write_text(txt[:200000])
        print(k, f["name"], r.status_code)
    (OUT / "escolhidos.json").write_text(json.dumps(escolhidos, ensure_ascii=False, indent=1))

    # INE
    r = s.get("https://www.ine.pt/ine/xml_indic.jsp?opc=3&lang=PT", timeout=300)
    blocos = re.findall(r"<indicator[\s\S]*?</indicator>", r.text)
    hits = []
    for b in blocos:
        t = re.search(r"<title>([\s\S]*?)</title>", b)
        c = re.search(r"<varcd>(.*?)</varcd>", b) or re.search(r'id="(\d+)"', b)
        if t and c and INE_RE.search(t.group(1)):
            hits.append((c.group(1), t.group(1).strip()))
    (OUT / "ine_catalogo_hits.txt").write_text("\n".join(f"{c} | {t}" for c, t in hits) + f"\n\n{len(blocos)} indicadores no catálogo")
    if not blocos:
        (OUT / "ine_catalogo_inicio.txt").write_text(r.text[:5000])
    res = []
    for c, t in hits[:40]:
        time.sleep(1)
        try:
            j = s.get(f"https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={c}&lang=PT", timeout=120).json()[0]
            dados = j.get("Dados", {})
            per = list(dados.keys())[:1]
            linhas = [x for k in per for x in dados[k]]
            res.append({"varcd": c, "titulo": t, "periodo": per, "ultimo": j.get("UltimoPref"),
                        "acores": [x for x in linhas if x.get("geocod") in ("2", "20", "PT", "30")][:12]})
        except Exception as e:  # noqa: BLE001
            res.append({"varcd": c, "titulo": t, "erro": str(e)})
    (OUT / "ine_candidatos.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
