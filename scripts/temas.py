"""Novos temas do site a partir dos ficheiros do SREA: habitação, população, exportações e produção,
custo de vida e trabalho, contas públicas, conta satélite do turismo, visitação e clima.

Procura nas listagens /wp-content/uploads/ dos últimos meses a versão mais recente de cada ficheiro
(os nomes mudam, por isso usa padrões) e escreve data/temas.csv (fonte, folha, serie, periodo, valor)
e data/temas_manifest.json. Cada parte é independente: se uma falhar, as outras seguem.

Fontes (periodo AAAA-MM, AAAA-Tn ou AAAA):
  HAB-Avaliacao   Mediana (€/m²)          Açores | Apartamentos | Moradias | <concelho>
  HAB-Credito     <indicador>             Portugal | Açores | Madeira
  HAB-Transacoes  Valor (€) | Número      Portugal | Açores | Madeira          (trimestral)
  HAB-Licencas    <quadro>                Açores | <ilha>
  POP-Residentes  Total | <grupo etário>  Açores | <ilha>                       (anual)
  POP-Concelhos   Total                   <concelho>                            (anual)
  POP-Indicadores <indicador>             Açores | <ilha>                       (anual)
  EXP-Comercio    Exportações | Importações   Total | <produto CPA>
  EXP-Bovinos     Cabeças | Peso (kg)     Açores | <ilha>
  EXP-Peixe       Peixe fresco (kg)       Açores | <ilha>
  EXP-Pesca       Quantidade (kg) | Valor (€)   Açores | <ilha>
  CUS-RMM         <indicador>             Açores                                (mensal, trimestre terminado no mês)
  CUS-ICT         Total | Custos salariais | Outros custos   Açores             (trimestral)
  CUS-IVCR        Índice | Variação homóloga (%)   Açores
  CUS-Combustiveis <combustível>          Açores | <ilha>
  PUB-Contas      <rubrica>               Açores                                (anual, milhões de €)
  CST-Turismo     VAB turístico | VAB | Output turístico | Output   <atividade> | Total   (anual, milhares de €)
  VIS-<grupo>     <quadro>                <linha>
  CLI-Meteo       Temperatura média (ºC) | Precipitação (mm) | Dias com precipitação   <ilha>
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import sys
import traceback
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DESDE = 2016
ILHAS = ["Santa Maria", "São Miguel", "Terceira", "Graciosa", "São Jorge", "Pico", "Faial", "Flores", "Corvo"]
MES3 = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
PADROES = {
    "avaliacao": r"Valor-Mediano-da-Avaliacao-Banc",
    "credito": r"Indicadores-do-credito-a-habitacao",
    "transacoes": r"Valor-e-Transacoes-de-Alojamentos-Familiares",
    "edificios": r"^\d{4}_\d{2}_Edificios_Licenciados",
    "fogos": r"^\d{4}_\d{2}_Total_Novos_Fogos",
    "construcoes": r"^\d{4}_\d{2}_Total_Construcoes_Novas",
    "populacao": r"Estimativas_Populacao_Residente.*\.xlsx$",
    "comercio": r"Comercio-Internacional-de-Bens",
    "bovinos": r"carne-bovina.*\.xlsx$",
    "peixe": r"Peixe-Fresco-Via-Aerea|peixe-fresco.*\.xlsx$",
    "pesca-kg": r"^Q2_[a-z]{3}_\d\d.*\.xlsx$",
    "pesca-eur": r"^Q3_[a-z]{3}_\d\d.*\.xlsx$",
    "rmm": r"^RMM-.*\.xlsx$",
    "ict": r"ICT_Acores_Trimestral",
    "ivcr": r"Serie-Longa-IVCR",
    "combustiveis": r"Combustiveis_jan",
    "contas": r"Rec_Desp|Quadro_Receita-e-Despesa|Receitas-e-Despesas-APRAA",
    "cst": r"^CST_RAA.*\.xlsx$",
    "centros": r"^CentrosAmbientais.*\.xlsx$",
    "pico": r"^MontanhaPico.*\.xlsx$",
    "grutas": r"^CavidadesVulcanicas.*\.xlsx$",
    "clima": r"Temperatura_Precipitacao",
}


def num(x) -> float | None:
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return None if x != x else float(x)
    s = str(x).strip().replace(" ", "").replace(" ", "")
    if s in ("-", "–"):
        return 0.0
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def txt(x) -> str:
    s = "" if x is None or (isinstance(x, float) and x != x) else str(x)
    return re.sub(r"\s+", " ", s).strip()


def sem_acentos(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def nome_regiao(s: str) -> str:
    s = re.sub(r"^\d+\s*-\s*", "", txt(s))
    if re.search(r"Regi[ãa]o Aut[óo]noma dos A[çc]ores|^RAA$|^A[çc]ores$|^Total$", s, re.I):
        return "Açores"
    return s


def linha(fonte, folha, serie, periodo, valor) -> dict:
    return {"fonte": fonte, "folha": folha, "serie": serie, "periodo": periodo, "valor": round(float(valor), 6)}


def ficheiros(meses: int = 20) -> dict[str, list[dict]]:
    from fetch_srea import list_folder
    hoje = dt.date.today()
    cat, y, m = [], hoje.year, hoje.month
    for _ in range(meses):
        try:
            cat += list_folder(f"{y}/{m:02d}/")
        except Exception as e:  # noqa: BLE001
            print("AVISO listagem", y, m, e, file=sys.stderr)
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    cat.sort(key=lambda f: (f["modified"], f["name"]), reverse=True)
    return {k: [f for f in cat if re.search(p, f["name"], re.I)] for k, p in PADROES.items()}


def ler_url(url: str, nome: str) -> dict[str, pd.DataFrame]:
    from fetch_srea import session
    r = session.get(url, timeout=180)
    r.raise_for_status()
    return ler_bytes(r.content, nome)


def ler_bytes(conteudo: bytes, nome: str) -> dict[str, pd.DataFrame]:
    eng = "xlrd" if nome.lower().endswith(".xls") else None
    return pd.read_excel(io.BytesIO(conteudo), sheet_name=None, header=None, engine=eng)


# ---------- blocos "rótulo | Ano | jan..dez" (licenças, bovinos, peixe, pesca, visitação) ----------

def blocos_mensais(df: pd.DataFrame) -> list[tuple[str, list[tuple[str, int, list[float | None]]]]]:
    """Devolve [(título, [(rótulo, ano, [12 valores])])] para cada cabeçalho 'Ano jan ... dez' da folha."""
    out = []
    n = len(df)
    cabecalhos = []
    for i in range(n):
        row = [txt(x) for x in df.iloc[i]]
        for j, c in enumerate(row):
            if c.lower() in ("ano", "anos") and j + 12 < len(row) and sem_acentos(row[j + 1])[:3] == "jan":
                cabecalhos.append((i, j))
                break
        else:
            # cabeçalho sem 'Ano' (ex.: quadros de pesca): '' | '' | Jan ... Dez
            for j in range(1, min(4, len(row))):
                if j + 12 <= len(row) and sem_acentos(row[j + 1])[:3] == "jan" and sem_acentos(row[j + 12])[:3] == "dez" and row[j] == "":
                    cabecalhos.append((i, j))
                    break
    for k, (i, j) in enumerate(cabecalhos):
        fim = cabecalhos[k + 1][0] if k + 1 < len(cabecalhos) else n
        titulo = ""
        for t in range(i - 1, max(-1, i - 5), -1):
            vals = [txt(x) for x in df.iloc[t] if txt(x)]
            if vals and not vals[0].lower().startswith(("unidade", "nota")):
                titulo = vals[0]
                break
        rot_col = j - 1
        rot = ""
        linhas = []
        for r in range(i + 1, fim):
            row = df.iloc[r]
            if txt(row.iloc[rot_col]):
                rot = txt(row.iloc[rot_col])
            ano = num(row.iloc[j])
            if not ano or not (1990 < ano < 2100):
                if txt(row.iloc[rot_col]).lower().startswith(("fonte", "nota")):
                    break
                continue
            vals = [num(row.iloc[j + 1 + m]) if j + 1 + m < len(row) else None for m in range(12)]
            linhas.append((rot, int(ano), vals))
        if linhas:
            # meses futuros vêm a zero ou vazios: o último mês com dados é o da primeira linha (total) de cada ano
            ult = {}
            for rot_, ano, vals in linhas:
                if ano not in ult:
                    ult[ano] = max([m for m, v in enumerate(vals) if v not in (None, 0.0)], default=-1)
            linhas = [(r_, a, [v if m <= ult[a] else None for m, v in enumerate(vs)]) for r_, a, vs in linhas]
            out.append((titulo, linhas))
    return out


def de_blocos(folhas, fonte: str, folha_fn) -> list[dict]:
    out = []
    for nome, df in folhas.items():
        for titulo, linhas in blocos_mensais(df):
            folha = folha_fn(nome, titulo)
            if not folha:
                continue
            for rot, ano, vals in linhas:
                for m, v in enumerate(vals):
                    if v is not None and ano >= DESDE:
                        out.append(linha(fonte, folha, nome_regiao(rot), f"{ano}-{m + 1:02d}", v))
    return out


# ---------- habitação ----------

def avaliacao(folhas) -> list[dict]:
    out = []
    q1 = next(v for k, v in folhas.items() if k.strip().lower() == "quadro 1")
    q2 = next(v for k, v in folhas.items() if k.strip().lower() == "quadro 2")
    for df, quadro in ((q1, 1), (q2, 2)):
        cab = next(i for i in range(6) if "periodo" in sem_acentos(txt(df.iat[i, 0])) or "período" in txt(df.iat[i, 0]).lower())
        cols = {}
        for j in range(1, df.shape[1]):
            h = txt(df.iat[cab, j])
            if not re.match(r"Mediana", h):
                continue
            partes = [p.strip() for p in re.split(r"\s+-\s+", h)]
            if quadro == 1:
                cols[j] = "Açores" if len(partes) == 1 else partes[1]
            else:
                cols[j] = partes[1] if len(partes) > 1 else h
        for i in range(cab + 1, len(df)):
            d = df.iat[i, 0]
            try:
                d = pd.Timestamp(d)
            except Exception:  # noqa: BLE001
                continue
            if pd.isna(d) or d.year < DESDE:
                continue
            for j, serie in cols.items():
                v = num(df.iat[i, j])
                if v:
                    out.append(linha("HAB-Avaliacao", "Mediana (€/m²)", serie, f"{d.year}-{d.month:02d}", v))
    return out


def credito(folhas) -> list[dict]:
    df = next(iter(folhas.values()))
    reg_row = next(i for i in range(6) if any("Açores" in txt(x) for x in df.iloc[i]))
    ind_row = next(i for i in range(reg_row, reg_row + 5) if any("Taxa de Juro" in txt(x) for x in df.iloc[i]))
    regiao, cols = None, {}
    for j in range(1, df.shape[1]):
        r = txt(df.iat[reg_row, j])
        if r:
            regiao = "Portugal" if r == "Total" else ("Açores" if "Açores" in r else ("Madeira" if "Madeira" in r else r))
        ind = txt(df.iat[ind_row, j])
        if regiao in ("Portugal", "Açores", "Madeira") and ind:
            ind = re.sub(r"\s*\(€\)\s*$", " (€)", ind)
            if ind.lower().startswith("taxa de juro"):
                ind = "Taxa de juro implícita (%)"
            cols[j] = (regiao, ind)
    out = []
    for i in range(ind_row + 1, len(df)):
        try:
            d = pd.Timestamp(df.iat[i, 0])
        except Exception:  # noqa: BLE001
            continue
        if pd.isna(d) or d.year < DESDE:
            continue
        for j, (reg, ind) in cols.items():
            v = num(df.iat[i, j])
            if v is not None:
                if ind.startswith("Taxa de juro") and v < 1:
                    v *= 100
                out.append(linha("HAB-Credito", ind, reg, f"{d.year}-{d.month:02d}", v))
    return out


def transacoes(folhas) -> list[dict]:
    df = next(v for k, v in folhas.items() if k.strip().upper() == "Q1")
    reg_row = next(i for i in range(8) if any("Açores" in txt(x) or "Total" == txt(x) for x in df.iloc[i]))
    out = []
    regs = {}
    for j in range(1, df.shape[1]):
        r = txt(df.iat[reg_row, j])
        if r == "Total" or "Açores" in r or "Madeira" in r:
            regs[j] = "Portugal" if r == "Total" else ("Açores" if "Açores" in r else "Madeira")
    for i in range(reg_row + 1, len(df)):
        m = re.match(r"([1-4])T(\d{4})", txt(df.iat[i, 0]))
        if not m or int(m.group(2)) < DESDE:
            continue
        per = f"{m.group(2)}-T{m.group(1)}"
        for j, reg in regs.items():
            v, n = num(df.iat[i, j]), num(df.iat[i, j + 1]) if j + 1 < df.shape[1] else None
            if v is not None:
                out.append(linha("HAB-Transacoes", "Valor (€)", reg, per, v * 1000))
            if n is not None:
                out.append(linha("HAB-Transacoes", "Número", reg, per, n))
    return out


LICENCAS = {"edificios": "Edifícios licenciados", "fogos": "Fogos licenciados em construções novas",
            "construcoes": "Construções novas para habitação familiar"}


# ---------- população ----------

def populacao(folhas) -> list[dict]:
    out = []
    ind = {"Q03": "Variação populacional", "Q04": "Saldo natural", "Q05": "Índice de envelhecimento",
           "Q06": "Índice de longevidade", "Q09": "Índice de dependência total"}
    for nome, df in folhas.items():
        q = nome.strip().upper()
        if q != "Q01" and q not in ind:
            continue
        ini = next(i for i in range(12) if num(df.iat[i, 0]) and 1990 < num(df.iat[i, 0]) < 2100)
        grupos = {}
        if q == "Q01":
            hdr = next(i for i in range(ini) if txt(df.iat[i, 3]) == "Total")
            for j in range(3, 9):
                g = txt(df.iat[hdr, j])
                grupos[j] = g.replace(" - ", "–")
        else:
            grupos = {3: ind[q]}
        for i in range(ini, len(df)):
            ano = num(df.iat[i, 0])
            if not ano or not (1990 < ano < 2100):
                continue
            ilha, conc = txt(df.iat[i, 1]), txt(df.iat[i, 2])
            for j, g in grupos.items():
                v = num(df.iat[i, j])
                if v is None:
                    continue
                if conc:
                    if q == "Q01" and j == 3:
                        out.append(linha("POP-Concelhos", "Total", nome_regiao(conc), str(int(ano)), v))
                elif q == "Q01":
                    out.append(linha("POP-Residentes", g, nome_regiao(ilha), str(int(ano)), v))
                else:
                    out.append(linha("POP-Indicadores", g, nome_regiao(ilha), str(int(ano)), v))
    return out


# ---------- exportações ----------

MESES_LONGOS = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
                "novembro", "dezembro"]


def comercio(folhas) -> list[dict]:
    out = comercio_bruto(folhas)
    nomes = {}
    for r in sorted(out, key=lambda r: r["periodo"]):
        cod = r["serie"].split(" – ")[0]
        nomes[cod] = r["serie"]
    for r in out:
        r["serie"] = nomes[r["serie"].split(" – ")[0]]
    return out


def comercio_bruto(folhas) -> list[dict]:
    out = []
    for nome, df in folhas.items():
        if not re.fullmatch(r"\d{4}", nome.strip()) or int(nome) < DESDE:
            continue
        ano = int(nome)
        hdr = next(i for i in range(15) if any(sem_acentos(txt(x)) == "janeiro" for x in df.iloc[i]))
        mcols = {j: MESES_LONGOS.index(sem_acentos(txt(x))) + 1 for j, x in enumerate(df.iloc[hdr])
                 if sem_acentos(txt(x)) in MESES_LONGOS}
        tipo_col = next(j for j, x in enumerate(df.iloc[hdr]) if "Exporta" in txt(x))
        cod_col, des_col = tipo_col - 2, tipo_col - 1
        serie = None
        mes_max = 0
        linhas = []
        for i in range(hdr + 1, len(df)):
            t = txt(df.iat[i, tipo_col])
            if t not in ("Exp", "Imp"):
                continue
            cod, des = txt(df.iat[i, cod_col]), txt(df.iat[i, des_col])
            if t == "Exp":
                if des == "Total":
                    serie = "Total"
                elif des:
                    serie = f"{cod} – {des}" if cod else des
                else:
                    serie = None
                nivel = 0 if des == "Total" else (1 if len(cod) == 1 else 2)
            if not serie:
                continue
            for j, m in mcols.items():
                v = num(df.iat[i, j])
                if v is None:
                    continue
                if serie == "Total" and v:
                    mes_max = max(mes_max, m)
                linhas.append((("Exportações" if t == "Exp" else "Importações"), serie, m, v, nivel))
        for folha, serie, m, v, nivel in linhas:
            if m <= mes_max and nivel <= 2 and not serie.startswith("Outros"):
                out.append(linha("EXP-Comercio", folha, serie, f"{ano}-{m:02d}", v))
    return out


# ---------- custo de vida e trabalho ----------

def rmm(folhas) -> list[dict]:
    df = next(iter(folhas.values()))
    hdr = next(i for i in range(8) if any("Remuneração bruta total" in txt(x) for x in df.iloc[i]))
    nomes = {1: "Trabalhadores (milhares)", 2: "Remuneração bruta total média (€)",
             3: "Remuneração bruta regular média (€)", 4: "Remuneração base média (€)"}
    out = []
    for i in range(hdr + 1, len(df)):
        try:
            d = pd.Timestamp(df.iat[i, 0])
        except Exception:  # noqa: BLE001
            continue
        if pd.isna(d) or d.year < DESDE:
            continue
        for j, n in nomes.items():
            v = num(df.iat[i, j])
            if v is not None:
                out.append(linha("CUS-RMM", n, "Açores", f"{d.year}-{d.month:02d}", v))
    return out


def ict(folhas) -> list[dict]:
    df = next(v for k, v in folhas.items() if "1" in k)
    hdr = next(i for i in range(8) if txt(df.iat[i, 2]) == "Total")
    out = []
    for i in range(hdr + 1, len(df)):
        m = re.match(r"(\d)\.?º? trimestre (\d{4})", txt(df.iat[i, 1]))
        if not m:
            continue
        for j in (2, 3, 4):
            v = num(df.iat[i, j])
            if v is not None:
                out.append(linha("CUS-ICT", txt(df.iat[hdr, j]), "Açores", f"{m.group(2)}-T{m.group(1)}", v))
    return out


def ivcr(folhas) -> list[dict]:
    df = folhas.get("1")
    hdr = next(i for i in range(8) if "Meses" in txt(df.iat[i, 0]))
    out = []
    for i in range(hdr + 1, len(df)):
        try:
            d = pd.Timestamp(df.iat[i, 0])
        except Exception:  # noqa: BLE001
            continue
        if pd.isna(d) or d.year < DESDE:
            continue
        for j, n in ((1, "Índice (2021 = 100)"), (3, "Variação homóloga (%)")):
            v = num(df.iat[i, j])
            if v is not None:
                out.append(linha("CUS-IVCR", n, "Açores", f"{d.year}-{d.month:02d}", v))
    return out


def combustiveis(folhas) -> list[dict]:
    out = []
    for nome, df in folhas.items():
        reg = nome_regiao(nome.strip())
        if reg != "Açores" and reg not in ILHAS:
            continue
        hdr = next((i for i in range(10) if txt(df.iat[i, 0]) == "Data"), None)
        if hdr is None:
            continue
        cols = {j: txt(df.iat[hdr, j]) for j in range(1, min(df.shape[1], 12)) if txt(df.iat[hdr, j])}
        for i in range(hdr + 1, len(df)):
            try:
                d = pd.Timestamp(df.iat[i, 0])
            except Exception:  # noqa: BLE001
                continue
            if pd.isna(d) or d.year < DESDE:
                continue
            for j, c in cols.items():
                v = num(df.iat[i, j])
                if reg != "Açores" and not re.match(r"Gasolina sem Chumbo \(I\.O\.95\)|Gasóleo$", c):
                    continue
                if v is not None and txt(df.iat[i, j]) not in ("x",):
                    out.append(linha("CUS-Combustiveis", c, reg, f"{d.year}-{d.month:02d}", v))
    return out


# ---------- contas públicas ----------

def contas(folhas) -> list[dict]:
    df = next(iter(folhas.values()))
    hdr = next(i for i in range(10) if "Operação" in txt(df.iat[i, 0]))
    anos = {j: int(num(df.iat[hdr, j])) for j in range(1, df.shape[1]) if num(df.iat[hdr, j])}
    out = []
    for i in range(hdr + 1, len(df)):
        rot = txt(df.iat[i, 0])
        if not rot or rot.startswith(("Por Mem", "Fonte", "INE", "Notas", "(", "x -", "Sistema", "Base")):
            continue
        r = sem_acentos(rot)
        if r.startswith("receita") and "tota" in r:
            rot = "Receita total"
        elif r.startswith("despesa") and "tota" in r:
            rot = "Despesa total"
        elif r.startswith("receita") and "capital" in r:
            rot = "Receita de capital"
        elif r.startswith("outra") and "despesa" in r and "corrente" in r:
            rot = "Outras despesas correntes"
        elif r.startswith("outra") and "despesa" in r and "capital" in r:
            rot = "Outras despesas de capital"
        elif r.startswith("produto interno bruto"):
            rot = "PIB"
        elif r.startswith("divida"):
            rot = "Dívida bruta"
        elif r.startswith("investimento"):
            rot = "Investimento"
        for j, a in anos.items():
            v = num(df.iat[i, j])
            if v is not None and txt(df.iat[i, j]) != "x":
                out.append(linha("PUB-Contas", rot, "Açores", str(a), v))
    return out


def cst(folhas) -> list[dict]:
    """CST_OI_AAAA: por atividade característica, output e VAB (turístico e total); totais da economia,
    consumo do turismo no território e peso do turismo na oferta (%)."""
    out = []
    for nome, df in folhas.items():
        m = re.match(r"CST_OI_(\d{4})", nome.strip())
        if not m:
            continue
        ano = m.group(1)
        hdr = next(i for i in range(12) if any("Output turístico" in txt(x) for x in df.iloc[i]))
        atividade = None
        cols = {}
        for j in range(1, df.shape[1]):
            a = txt(df.iat[hdr - 1, j]) or txt(df.iat[hdr - 2, j])
            if a:
                atividade = re.sub(r"^\d+\.\s*", "", a)
            t = txt(df.iat[hdr, j])
            if atividade and t in ("Output turístico", "Output"):
                cols[j] = (atividade, t == "Output turístico")
            elif a:
                cols[j] = (atividade, None)
        lin = {}
        for i in range(hdr + 1, len(df)):
            rot = txt(df.iat[i, 0])
            if rot.startswith("VAB"):
                lin["VAB"] = i
            elif rot.startswith("Output total"):
                lin["Output"] = i
        for ind, i in lin.items():
            for j, (act, tur) in cols.items():
                v = num(df.iat[i, j])
                if v is None or txt(df.iat[i, j]) == "//":
                    continue
                if tur is None:
                    a = sem_acentos(act)
                    if a.startswith("producao interna turistica"):
                        folha, serie = f"{ind} turístico", "Economia"
                    elif a.startswith("producao interna"):
                        folha, serie = ind, "Economia"
                    elif a.startswith("consumo do turismo") and ind == "Output":
                        folha, serie = "Consumo do turismo no território", "Economia"
                    elif a.startswith("peso do turismo") and ind == "Output":
                        folha, serie = "Peso do turismo na oferta (%)", "Economia"
                    else:
                        continue
                else:
                    folha, serie = (f"{ind} turístico" if tur else ind), act
                out.append(linha("CST-Turismo", folha, serie, ano, v))
    return out


# ---------- visitação e clima ----------

def visitacao(grupo: str):
    def folha_fn(nome, titulo):
        t = titulo or nome
        if re.search(r"nacionalidade|pa[ií]s", t, re.I) or "Portugal" in t:
            return "Por nacionalidade"
        if re.search(r"por centro|por cavidade|por gruta", t, re.I):
            return "Por local"
        return t
    def fn(folhas):
        rows = de_blocos(folhas, f"VIS-{grupo}", folha_fn)
        # dá nomes estáveis às folhas: a 1.ª (por ilha ou total) passa a 'Total'
        folhas_vistas = []
        for r in rows:
            if r["folha"] not in folhas_vistas:
                folhas_vistas.append(r["folha"])
        mapa = {}
        for f in folhas_vistas:
            series = {r["serie"] for r in rows if r["folha"] == f}
            if "Portugal" in series or "Alemanha" in series:
                mapa[f] = "Por nacionalidade"
            elif series & set(ILHAS):
                mapa[f] = "Por ilha"
            elif f == folhas_vistas[0]:
                mapa[f] = "Total"
            else:
                mapa[f] = f[:80]
        for r in rows:
            r["folha"] = mapa[r["folha"]]
            if r["folha"] == "Por nacionalidade" and r["serie"] == "Açores":
                r["serie"] = "Total"
        return rows
    return fn


def clima(folhas, ano: int) -> list[dict]:
    out = []
    for nome, df in folhas.items():
        m = sem_acentos(nome.strip())[:3]
        if m not in MES3:
            continue
        mes = MES3.index(m) + 1
        hdr = next((i for i in range(6) if txt(df.iat[i, 0]) == "Ilha"), None)
        if hdr is None:
            continue
        for i in range(hdr + 1, len(df)):
            ilha = txt(df.iat[i, 0])
            if ilha not in ILHAS:
                continue
            for j, n in ((1, "Temperatura média (ºC)"), (6, "Precipitação (mm)"), (4, "Dias com precipitação")):
                v = num(df.iat[i, j]) if j < df.shape[1] else None
                if v is not None and txt(df.iat[i, j]) not in ("-", ""):
                    out.append(linha("CLI-Meteo", n, ilha, f"{ano}-{mes:02d}", v))
    return out


def so_ilhas(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["serie"] == "Açores" or r["serie"] in ILHAS]


def partes() -> dict:
    lic = {k: (lambda folhas, k=k: de_blocos(folhas, "HAB-Licencas", lambda n, t, k=k: LICENCAS[k])) for k in LICENCAS}
    return {
        "avaliacao": avaliacao, "credito": credito, "transacoes": transacoes, **lic,
        "populacao": populacao, "comercio": comercio,
        "bovinos": lambda f: de_blocos(f, "EXP-Bovinos", lambda n, t: "Cabeças" if "mero" in n else ("Peso (kg)" if "Peso" in n else None)),
        "peixe": lambda f: de_blocos(f, "EXP-Peixe", lambda n, t: "Peixe fresco (kg)"),
        "pesca-kg": lambda f: so_ilhas(de_blocos(f, "EXP-Pesca", lambda n, t: "Quantidade (kg)")),
        "pesca-eur": lambda f: so_ilhas(de_blocos(f, "EXP-Pesca", lambda n, t: "Valor (€)")),
        "rmm": rmm, "ict": ict, "ivcr": ivcr, "combustiveis": combustiveis, "contas": contas, "cst": cst,
        "centros": visitacao("Centros"), "pico": visitacao("Pico"), "grutas": visitacao("Grutas"),
    }


def processar(k: str, folhas, nome: str) -> list[dict]:
    if k == "clima":
        m = re.search(r"(20\d\d)", nome)
        return clima(folhas, int(m.group(1)) if m else dt.date.today().year)
    return partes()[k](folhas)


def main() -> int:
    fs = ficheiros()
    linhas, manifest = [], {}
    vistos = set()
    for k in PADROES:
        lista = fs.get(k) or []
        if not lista:
            print("AVISO: sem ficheiro para", k, file=sys.stderr)
            continue
        # licenças, pesca: os ficheiros mensais só trazem 2 anos; lê também os 3 anteriores (o mais recente prevalece)
        extra = 3 if k in ("edificios", "fogos", "construcoes", "pesca-kg", "pesca-eur", "clima") else 0
        for idx, f in enumerate(lista[: 1 + extra]):
            try:
                rows = processar(k, ler_url(f["url"], f["name"]), f["name"])
            except Exception:  # noqa: BLE001
                print("ERRO em", k, f["name"], file=sys.stderr)
                traceback.print_exc()
                continue
            novos = 0
            for r in rows:
                chave = (r["fonte"], r["folha"], r["serie"], r["periodo"])
                if chave in vistos:
                    continue
                vistos.add(chave)
                linhas.append(r)
                novos += 1
                if idx == 0:
                    manifest.setdefault(r["fonte"], {"name": f["name"], "url": f["url"], "modified": f["modified"]})
            print(k, f["name"], len(rows), "linhas,", novos, "novas")
    if not linhas:
        return 1
    with open(ROOT / "data" / "temas.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["fonte", "folha", "serie", "periodo", "valor"])
        w.writeheader()
        w.writerows(linhas)
    (ROOT / "data" / "temas_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print(len(linhas), "linhas no total")
    return 0


if __name__ == "__main__":
    sys.exit(main())
