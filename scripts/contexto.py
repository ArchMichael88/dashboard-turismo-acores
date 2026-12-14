"""Contexto económico dos Açores a partir dos ficheiros do SREA (separador "Contexto económico").

Procura nas listagens /wp-content/uploads/ dos últimos meses a versão mais recente de cada ficheiro
(os nomes mudam de mês para mês, por isso usa padrões) e escreve data/contexto.csv:
  CTX-IAE     IAE        Açores                 AAAA-MM   Indicador de Atividade Económica (variação homóloga, mm3m, %)
  CTX-ICP     ICP        Açores                 AAAA-MM   Indicador do Consumo Privado (variação homóloga, %)
  CTX-IPC     Índice     Total | classe ECOICOP AAAA-MM   Índice de preços no consumidor (base 2025 = 100)
  CTX-TPA     <tipo de operação>  <origem do cartão>  AAAA-MM   valor (€) em terminais de pagamento e caixas (SIBS)
  CTX-TPA-Ilha  <origem do cartão>  <ilha>     AAAA-MM   valor (€) de compras (Pag Serviços/Compras)
  CTX-Emprego <indicador> Açores                AAAA-Tn   Inquérito ao Emprego (milhares ou %)
Cada parte é independente: se uma falhar, as outras seguem.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import sys
import traceback
from pathlib import Path

import pandas as pd

from fetch_srea import list_folder, session

ROOT = Path(__file__).resolve().parent.parent
DESDE = 2019
PADROES = {
    "IAE": r"Serie-longa-IAE.*\.xlsx$",
    "ICP": r"ICP.*SerieLonga.*\.xlsx?$",
    "IPC": r"IPC-Base-\d{4}-.-Serie-Longa.*\.xlsx$",
    "TPA": r"Operacoes-em-TPA-e-CA-valor-serie.*\.xlsx$",
    "Emprego": r"T_\d{4}_Quadros_Publicacao_IE_SREA.*\.xlsx$",
}
MESES = {m: i + 1 for i, m in enumerate(["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"])}
CONCELHO_ILHA = {
    "Vila do Porto": "Santa Maria", "Ponta Delgada": "São Miguel", "Lagoa": "São Miguel", "Ribeira Grande": "São Miguel",
    "Vila Franca do Campo": "São Miguel", "Povoação": "São Miguel", "Nordeste": "São Miguel",
    "Angra do Heroísmo": "Terceira", "Praia da Vitória": "Terceira", "Vila da Praia da Vitória": "Terceira",
    "Santa Cruz da Graciosa": "Graciosa", "Velas": "São Jorge", "Calheta": "São Jorge", "Calheta (R.A.A.)": "São Jorge",
    "Lajes do Pico": "Pico", "Madalena": "Pico", "São Roque do Pico": "Pico", "Horta": "Faial",
    "Lajes das Flores": "Flores", "Santa Cruz das Flores": "Flores", "Corvo": "Corvo",
}


def num(x) -> float | None:
    try:
        v = float(str(x).replace(",", ".").strip())
        return v if v == v else None
    except ValueError:
        return None


def ficheiros() -> dict[str, list[dict]]:
    """Para cada tema, os ficheiros encontrados, do mais recente para o mais antigo."""
    hoje = dt.date.today()
    cat = []
    y, m = hoje.year, hoje.month
    for _ in range(14):
        try:
            cat += list_folder(f"{y}/{m:02d}/")
        except Exception as e:  # noqa: BLE001
            print("AVISO listagem", y, m, e, file=sys.stderr)
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    cat.sort(key=lambda f: (f["modified"], f["name"]), reverse=True)
    out = {}
    for k, p in PADROES.items():
        fs = [f for f in cat if re.search(p, f["name"], re.I)]
        if fs:
            out[k] = fs
    return out


def ler(f: dict) -> dict[str, pd.DataFrame]:
    r = session.get(f["url"], timeout=180)
    r.raise_for_status()
    eng = "xlrd" if f["name"].lower().endswith(".xls") else None
    return pd.read_excel(io.BytesIO(r.content), sheet_name=None, header=None, engine=eng)


def serie_mensal(df: pd.DataFrame, fonte: str, folha: str) -> list[dict]:
    """Folhas IAE/ICP: coluna 0 = ano (só na 1.ª linha do ano), 1 = mês (abreviado ou número), 2 = valor."""
    out, ano = [], None
    for _, r in df.iterrows():
        a = num(r[0])
        if a and 1990 < a < 2100:
            ano = int(a)
        mes = r[1]
        mi = MESES.get(str(mes).strip().lower()[:3]) if not num(mes) else int(num(mes))
        v = num(r[2])
        if ano and mi and 1 <= mi <= 12 and v is not None and ano >= DESDE:
            out.append({"fonte": fonte, "folha": folha, "serie": "Açores", "periodo": f"{ano}-{mi:02d}", "valor": round(v, 4)})
    return out


def ipc(folhas: dict[str, pd.DataFrame]) -> list[dict]:
    out = []
    for nome, col_rot in (("Q2", 0), ("Q1", 1)):  # Q2: total; Q1: classes ECOICOP (código na col. 0, nome na 1)
        df = folhas[nome]
        cab = next(i for i in range(10) if any(isinstance(x, (dt.datetime, pd.Timestamp)) for x in df.iloc[i]))
        datas = {j: pd.Timestamp(x) for j, x in enumerate(df.iloc[cab]) if isinstance(x, (dt.datetime, pd.Timestamp))}
        for i in range(cab + 1, len(df)):
            rot = str(df.iat[i, col_rot]).strip()
            if rot in ("nan", "") or (nome == "Q2" and rot != "Total"):
                continue
            for j, d in datas.items():
                v = num(df.iat[i, j])
                if v is not None and d.year >= DESDE:
                    out.append({"fonte": "CTX-IPC", "folha": "Índice", "serie": rot, "periodo": f"{d.year}-{d.month:02d}", "valor": v})
    return out


def tpa(folhas: dict[str, pd.DataFrame]) -> list[dict]:
    nome = next(n for n in folhas if n.upper().startswith("DADOS"))
    df = folhas[nome]
    df.columns = [str(c).strip() for c in df.iloc[0]]
    df = df.iloc[1:]
    meses = {m: i + 1 for i, m in enumerate(["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                                               "setembro", "outubro", "novembro", "dezembro"])}
    col_v = next(c for c in df.columns if c.lower().startswith("valor"))
    df = df.assign(per=[f"{int(a)}-{meses[str(m).strip().lower()]:02d}" for a, m in zip(df["Ano"], df["Mês"])],
                   v=pd.to_numeric(df[col_v], errors="coerce").fillna(0))
    df = df[df["per"] >= f"{DESDE}-01"]
    desconhecidos = sorted(set(df["Concelho"]) - set(CONCELHO_ILHA))
    if desconhecidos:
        print("AVISO concelhos sem ilha:", desconhecidos, file=sys.stderr)
    df = df.assign(ilha=df["Concelho"].map(CONCELHO_ILHA).fillna("Outra"))
    out = []
    for (tipo, orig, per), v in df.groupby(["Tipo de Operação", "Origem do cartão", "per"])["v"].sum().items():
        out.append({"fonte": "CTX-TPA", "folha": tipo, "serie": orig, "periodo": per, "valor": float(v)})
    comp = df[df["Tipo de Operação"].str.contains("Compras", case=False)]
    for (orig, ilha, per), v in comp.groupby(["Origem do cartão", "ilha", "per"])["v"].sum().items():
        out.append({"fonte": "CTX-TPA-Ilha", "folha": orig, "serie": ilha, "periodo": per, "valor": float(v)})
    return out


def emprego(folhas: dict[str, pd.DataFrame]) -> list[dict]:
    alvos = [("Quadro 4", "População empregada", "População empregada (milhares)"),
             ("Quadro 10", "Taxa de desemprego", "Taxa de desemprego (%)"),
             ("Quadro 3", "Taxa de atividade", "Taxa de atividade (%)"),
             ("Quadro 6", "I:", "Empregados no alojamento e restauração (milhares)")]
    out = []
    for q, inicio, nome in alvos:
        df = folhas.get(q)
        if df is None:
            continue
        cab = next(i for i in range(8) if any("trimestre" in str(x) for x in df.iloc[i]))
        pers = {}
        for j, x in enumerate(df.iloc[cab]):
            m = re.match(r"(\d)\.?º? trimestre (\d{4})", str(x))
            if m:
                pers[j] = f"{m.group(2)}-T{m.group(1)}"
        for i in range(cab + 1, len(df)):
            if str(df.iat[i, 0]).strip().startswith(inicio) and str(df.iat[i, 1]).strip() == "HM":
                for j, p in pers.items():
                    v = num(df.iat[i, j])
                    if v is not None:
                        out.append({"fonte": "CTX-Emprego", "folha": nome, "serie": "Açores", "periodo": p, "valor": v})
                break
    return out


def main() -> int:
    fs = ficheiros()
    print("ficheiros:", {k: f[0]["name"] for k, f in fs.items()})
    linhas, manifest = [], {}
    partes = {
        "IAE": lambda d: serie_mensal(next(v for k, v in d.items() if "IAE" in k.upper()), "CTX-IAE", "IAE"),
        "ICP": lambda d: serie_mensal(next(iter(d.values())), "CTX-ICP", "ICP"),
        "IPC": ipc, "TPA": tpa, "Emprego": emprego,
    }
    for k, fn in partes.items():
        if k not in fs:
            print("AVISO: sem ficheiro para", k, file=sys.stderr)
            continue
        try:
            # o emprego só traz 5 trimestres por ficheiro: lê também as publicações anteriores (a mais recente prevalece)
            rows = fn(ler(fs[k][0]))
            if k == "Emprego":
                vistos = {(r["folha"], r["periodo"]) for r in rows}
                for f in fs[k][1:6]:
                    try:
                        for r in fn(ler(f)):
                            if (r["folha"], r["periodo"]) not in vistos:
                                vistos.add((r["folha"], r["periodo"]))
                                rows.append(r)
                    except Exception as e:  # noqa: BLE001
                        print("AVISO emprego", f["name"], e, file=sys.stderr)
            print(k, len(rows), "linhas", rows[-1] if rows else "")
            linhas += rows
            fonte = rows[0]["fonte"] if rows else f"CTX-{k}"
            manifest[fonte] = {"name": fs[k][0]["name"], "url": fs[k][0]["url"], "modified": fs[k][0]["modified"]}
            if k == "TPA":
                manifest["CTX-TPA-Ilha"] = manifest[fonte]
        except Exception:  # noqa: BLE001
            print("ERRO em", k, file=sys.stderr)
            traceback.print_exc()
    if not linhas:
        return 1
    with open(ROOT / "data" / "contexto.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["fonte", "folha", "serie", "periodo", "valor"])
        w.writeheader()
        w.writerows(linhas)
    (ROOT / "data" / "contexto_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
