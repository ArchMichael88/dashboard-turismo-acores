"""Extrai séries temporais das folhas em data/sheets/ para data/series.csv (formato longo).

Heurística genérica (a afinar depois de ver os ficheiros reais):
- procura uma linha de cabeçalho com vários períodos (anos, meses, datas);
- cada linha abaixo com um rótulo de texto e valores numéricos vira uma série;
- se os períodos estiverem na primeira coluna (tabela transposta), faz o inverso.
Saída: fonte, folha, serie, periodo (AAAA-MM ou AAAA), valor.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHEETS = ROOT / "data" / "sheets"

MESES = {
    "jan": 1, "fev": 2, "feb": 2, "mar": 3, "abr": 4, "apr": 4, "mai": 5, "may": 5,
    "jun": 6, "jul": 7, "ago": 8, "aug": 8, "set": 9, "sep": 9, "out": 10, "oct": 10,
    "nov": 11, "dez": 12, "dec": 12,
}


def norm_period(v: str, ano_corrente: int | None = None) -> str | None:
    s = str(v).strip().lower()
    if not s or s == "nan":
        return None
    m = re.match(r"^(\d{4})-(\d{2})-\d{2}", s)  # data excel convertida
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    m = re.match(r"^(\d{4})(?:\.0)?$", s)
    if m and 1990 <= int(m.group(1)) <= 2100:
        return m.group(1)
    m = re.match(r"^(\d{4})\s*[-/ .]?\s*([a-zç]{3})", s) or None
    if m and m.group(2)[:3] in MESES:
        return f"{m.group(1)}-{MESES[m.group(2)[:3]]:02d}"
    m = re.match(r"^([a-zç]{3})[a-zç]*\.?\s*[-/ ]?\s*(\d{2,4})$", s)
    if m and m.group(1) in MESES:
        y = int(m.group(2))
        y = y + 2000 if y < 100 else y
        return f"{y}-{MESES[m.group(1)]:02d}"
    m = re.match(r"^([a-zç]{3})[a-zç]*\.?$", s)
    if m and m.group(1) in MESES and ano_corrente:
        return f"{ano_corrente}-{MESES[m.group(1)]:02d}"
    return None


def to_num(v: str) -> float | None:
    s = str(v).strip().replace(" ", "").replace(" ", "")
    if s in ("", "nan", "-", "..", "x", "§"):
        return None
    try:
        return float(s)
    except ValueError:
        s2 = s.replace(".", "").replace(",", ".")
        try:
            return float(s2)
        except ValueError:
            return None


def parse_srea_mensal(rows: list[list[str]]) -> list[tuple[str, str, float]] | None:
    """Layout típico SREA: cabeçalho jan..dez; linhas = rótulo (só na 1.ª linha), ano, 12 meses."""
    for i, row in enumerate(rows[:15]):
        meses = {j: MESES[c.strip().lower()[:3]] for j, c in enumerate(row)
                 if c.strip().lower()[:3] in MESES and len(c.strip()) <= 9}
        if len(meses) >= 6:
            break
    else:
        return None
    first = min(meses)
    ycol = first - 1
    out, label, parent = [], None, None
    for r in rows[i + 1:]:
        if not r:
            continue
        lab = " ".join(c.strip() for c in r[:ycol] if c.strip())
        if lab:
            if lab.lower().startswith(("nota", "fonte", "notas", "sinais", "*")):
                break
            # Subcategorias que se repetem sob vários indicadores (ex.: TER) levam o indicador à frente
            if lab.lower().startswith(("residentes", "portugal", "estrangeiro")) and parent:
                label = f"{parent} - {lab}"
            else:
                label = parent = lab
        if ycol < 0 or ycol >= len(r):
            continue
        m = re.match(r"^(\d{4})(?:\.0)?$", r[ycol].strip())
        if not m or not label:
            continue
        ano = m.group(1)
        for j, mes in meses.items():
            if j < len(r):
                v = to_num(r[j])
                if v is not None:
                    out.append((label, f"{ano}-{mes:02d}", v))
    return out


def parse_trimestral(rows: list[list[str]]) -> list[tuple[str, str, float]] | None:
    for i, row in enumerate(rows[:15]):
        tri = {}
        for j, c in enumerate(row):
            m = re.match(r"^\s*([1-4])\.?\s*º?\s*trim\.?\s*(\d{4})", c, re.I)
            if m:
                tri[j] = f"{m.group(2)}-T{m.group(1)}"
        if len(tri) >= 4:
            break
    else:
        return None
    first = min(tri)
    out = []
    for r in rows[i + 1:]:
        lab = " - ".join(c.strip() for c in r[:first] if c.strip())
        if not lab or lab.lower().startswith(("nota", "fonte")):
            continue
        for j, p in tri.items():
            if j < len(r):
                v = to_num(r[j])
                if v is not None:
                    out.append((lab, p, v))
    return out


def norm_label(s: str, fonte: str = "") -> str:
    """Harmoniza rótulos que o SREA escreve de forma diferente entre versões."""
    total = "Dormidas" if "Dormidas" in fonte else "Hóspedes" if "Hospedes" in fonte else None
    if total:
        s = re.sub(r"^Açores$", total, s.strip())
        s = re.sub(r"^Açores - Portugal$", f"{total} - Residentes em Portugal", s)
        s = re.sub(r"^Açores - Estrangeiro$", f"{total} - Residentes no Estrangeiro", s)
    s = {"Estados Unidos": "Estados Unidos da América", "Suiça": "Suíça"}.get(s.strip(), s)
    s = re.sub(r"\s*\((unidades|número|n\.º de noites|camas|%|N\.º)\)", "", s.strip(), flags=re.I)
    s = re.sub(r"\bNº\s", "N.º ", s)
    s = s.replace("Custos com Pessoal", "Gastos com Pessoal")
    return re.sub(r"\s+", " ", s).strip()


def parse_rows(rows: list[list[str]]) -> list[tuple[str, str, float]]:
    for fn in (parse_srea_mensal, parse_trimestral):
        res = fn(rows)
        if res:
            return res
    out = []
    # 1) períodos em linha de cabeçalho
    best = None
    for i, row in enumerate(rows[:40]):
        periods = {j: norm_period(c) for j, c in enumerate(row)}
        periods = {j: p for j, p in periods.items() if p}
        if len(periods) >= 3 and (best is None or len(periods) > len(best[1])):
            best = (i, periods)
    if best:
        i0, periods = best
        # se o cabeçalho tem só meses e a linha acima tem anos, combina
        for r in rows[i0 + 1:]:
            label = next((c.strip() for c in r[: min(periods)] if c.strip() and to_num(c) is None), None)
            if not label:
                continue
            for j, p in periods.items():
                if j < len(r):
                    val = to_num(r[j])
                    if val is not None:
                        out.append((label, p, val))
        if out:
            return out
    # 2) períodos na primeira coluna (transposta)
    hdr_idx = None
    for i, row in enumerate(rows[:40]):
        texts = [c for c in row[1:] if c.strip() and to_num(c) is None]
        if len(texts) >= 2:
            hdr_idx = i
            break
    if hdr_idx is None:
        return out
    header = rows[hdr_idx]
    ano = None
    for r in rows[hdr_idx + 1:]:
        if not r:
            continue
        first = r[0].strip()
        if re.match(r"^\d{4}(\.0)?$", first):
            ano = int(float(first))
        p = norm_period(first, ano)
        if not p and len(r) > 1:
            p = norm_period(r[1], ano)
        if not p:
            continue
        for j in range(1, len(r)):
            if j < len(header) and header[j].strip():
                val = to_num(r[j])
                if val is not None:
                    out.append((header[j].strip(), p, val))
    return out


def main() -> int:
    index = json.loads((ROOT / "data" / "sheets_index.json").read_text())
    resumo: dict[str, int] = {}
    # (fonte, serie, periodo) -> (folha, valor); versões processadas da mais antiga para a mais recente,
    # por isso os valores revistos pelo SREA substituem os provisórios.
    valores: dict[tuple, tuple] = {}
    for fonte, sheets in index.items():
        nomes_folha = {}
        for sh in sorted(sheets, key=lambda x: x.get("versao", "")):
            with open(SHEETS / sh["csv"], encoding="utf-8") as f:
                rows = [list(r) for r in csv.reader(f)]
            # a folha pode mudar ligeiramente de nome entre versões: usa a posição como identidade
            pos = [x["sheet"] for x in sheets if x.get("versao") == sh.get("versao")].index(sh["sheet"])
            nomes_folha[pos] = sh["sheet"]
            recs = parse_rows(rows)
            for label, p, v in recs:
                valores[(fonte, pos, norm_label(label, fonte), p)] = v
            resumo[f"{fonte}/{sh.get('versao', '')}/{sh['sheet']}"] = len(recs)
        index[fonte] = nomes_folha
    with open(ROOT / "data" / "series.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["fonte", "folha", "serie", "periodo", "valor"])
        for (fonte, pos, label, p), v in sorted(valores.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2], kv[0][3])):
            w.writerow([fonte, index[fonte][pos], label, p, v])
    (ROOT / "data" / "series_resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=1))
    print(f"{len(valores)} valores extraídos")
    return 0


if __name__ == "__main__":
    sys.exit(main())
