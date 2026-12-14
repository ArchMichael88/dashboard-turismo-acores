"""Diagnóstico dos ficheiros SREA para os novos separadores (habitação, população, exportações,
custo de vida, contas públicas, clima, visitação, conta satélite). Despeja a estrutura em data/sondagem/temas/."""
from __future__ import annotations

import io
import json
import re
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "sondagem" / "temas"
s = requests.Session()
s.headers["User-Agent"] = "Mozilla/5.0 (compatible; dashboard-turismo-acores/1.0)"
TEMAS = {
    "hab-avaliacao": r"Valor-Mediano-da-Avaliacao-Bancario",
    "hab-credito": r"Indicadores-do-credito-a-habitacao",
    "hab-transacoes": r"Valor-e-Transacoes-de-Alojamentos-Familiares",
    "hab-edificios": r"^\d{4}_\d{2}_Edificios_Licenciados",
    "hab-fogos": r"^\d{4}_\d{2}_Total_Novos_Fogos",
    "hab-construcoes": r"^\d{4}_\d{2}_Total_Construcoes_Novas",
    "pop-estimativas": r"Estimativas_Populacao_Residente.*RAA",
    "pop-projecoes": r"Projeccoes-de-Populacao",
    "exp-internacional": r"Comercio-Internacional-de-Bens",
    "exp-carne": r"carne-bovina.*\.xlsx",
    "exp-peixe": r"Peixe-Fresco-Via-Aerea|peixe-fresco",
    "q1": r"^Q1_\w{3}_\d\d", "q2": r"^Q2_\w{3}_\d\d", "q3": r"^Q3_\w{3}_\d\d", "q4": r"^Q4_\w{3}_\d\d", "q5": r"^Q5_\w{3}_\d\d",
    "pesca-csv": r"pesca_csv",
    "preco-combustiveis": r"Combustiveis_jan",
    "preco-ivcr": r"Serie-Longa-IVCR",
    "preco-ict": r"ICT_Acores_Trimestral",
    "pub-recdesp": r"Rec_Desp",
    "hab-transacoes-antigo": r"Valor-e-Vendas-de-Alojamentos-Familiares-Nuts-2024",
    "pub-quadro": r"Quadro_Receita-e-Despesa",
    "pub-apraa": r"Receitas-e-Despesas-APRAA",
    "pub-contas-regiao": r"Contas-por-Regiao",
    "ins": r"^INS_",
    "rmm": r"^RMM-",
    "clima": r"Temperatura_Precipitacao",
    "vis-centros": r"^CentrosAmbientais",
    "vis-pico": r"^MontanhaPico",
    "vis-grutas": r"^CavidadesVulcanicas",
    "cst": r"^CST_RAA",
    "sinistralidade": r"Sinistralidade-Rodoviaria",
}


def dump(conteudo: bytes, ext: str) -> str:
    out = []
    if ext == "csv":
        return conteudo[:6000].decode("utf-8", "replace")
    try:
        folhas = pd.read_excel(io.BytesIO(conteudo), sheet_name=None, header=None, engine="xlrd" if ext == "xls" else None)
    except Exception as e:  # noqa: BLE001
        return f"ERRO a ler: {e}"
    for fn, df in list(folhas.items())[:12]:
        out.append(f"=== folha '{fn}' {df.shape}")
        out.append(df.iloc[:50, :18].to_string(max_colwidth=34))
        if len(df) > 50:
            out.append("... últimas linhas:")
            out.append(df.iloc[-8:, :18].to_string(max_colwidth=34))
    return "\n".join(out)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    cat = json.loads((ROOT / "data" / "catalog.json").read_text())
    cat.sort(key=lambda f: (f["modified"], f["name"]), reverse=True)
    escolhidos = {}
    for k, pat in TEMAS.items():
        f = next((f for f in cat if re.search(pat, f["name"], re.I)), None)
        if not f:
            (OUT / f"{k}.txt").write_text("sem ficheiro no catálogo")
            continue
        escolhidos[k] = f
        try:
            r = s.get(f["url"], timeout=120)
            if r.ok:
                (OUT / "raw").mkdir(exist_ok=True)
                (OUT / "raw" / f"{k}.{f['name'].rsplit('.', 1)[1].lower()}").write_bytes(r.content)
            txt = f"# {f['url']} ({f['modified']})\n" + (dump(r.content, f["name"].rsplit('.', 1)[1].lower()) if r.ok else f"HTTP {r.status_code}")
        except Exception as e:  # noqa: BLE001
            txt = f"ERRO {e}"
        (OUT / f"{k}.txt").write_text(txt[:150000])
        print(k, f["name"])
    (OUT / "escolhidos.json").write_text(json.dumps(escolhidos, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
