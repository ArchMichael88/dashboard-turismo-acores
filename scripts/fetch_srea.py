"""Descarrega do SREA as versões mais recentes dos ficheiros de turismo e transportes.

Percorre as listagens públicas /wp-content/uploads/AAAA/MM/ dos últimos meses,
guarda um catálogo de todas as folhas de cálculo encontradas (data/catalog.json)
e descarrega para data/raw/ a versão mais recente de cada ficheiro relevante.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urljoin

import requests

BASE = "https://srea.azores.gov.pt/wp-content/uploads/"
ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
MONTHS_BACK = 26

# Ficheiros a seguir. Chave = nome lógico; valor = regex sobre o nome do ficheiro.
TARGETS = {
    # Hotelaria tradicional
    "HT-Dormidas-Ilha": r"^HT-Dormidas-Ilha",
    "HT-Hospedes-Ilha": r"^HT-Hospedes-Ilha",
    "HT-Dormidas-PR-Total": r"^HT-Dormidas-PR-Total",
    "HT-Hospedes-PR-Total": r"^HT-Hospedes-PR-Total",
    "HT-Cap-Taxas-Ocupacao": r"^HT-Cap\.?-e-Taxas",
    "HT-Proveitos-Custos": r"^HT-Prov",
    "HT-TER-AL-Dormidas-PR-Total": r"^HT-TER-e-AL-Dormidas",
    # Alojamento local
    "AL-Dormidas-Ilha": r"^AL-Dormidas-Ilha",
    "AL-Hospedes-Ilha": r"^AL-Hospedes-Ilha",
    "AL-Dormidas-PR-Total": r"^AL-Dormidas-PR-Total",
    "AL-Hospedes-PR-Total": r"^AL-Hospedes-PR-Total",
    "AL-Cap-Taxas-Ocupacao": r"^AL-Cap\.?-e-Taxas",
    # Turismo no espaço rural
    "TER": r"^Turismo-no-Espaco-Rural",
    # Transportes
    "TR-Mercadorias-Maritimas": r"^Entradas-e-saidas-de-mercadorias-por-via-maritima-infranual",
    "TR-Passageiros-Horta-Madalena": r"^transportes-Horta-madalena",
    # O SREA republica o quadro Horta-Madalena como Q3.xlsx; só fica se o conteúdo o confirmar
    "TR-Passageiros-Horta-Madalena-Q3": r"^Q3(?:[-_](?!pesca)[A-Za-z0-9_-]*)?\.xlsx$",
}
CONTENT_CHECK = {"TR-Passageiros-Horta-Madalena-Q3": "Horta e Madalena"}
SHEET_EXT = (".xlsx", ".xls", ".csv")

ROW_RE = re.compile(
    r'<a href="([^"?/][^"]*)">[^<]*</a>\s*</td>\s*<td[^>]*>\s*(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\s*</td>\s*<td[^>]*>\s*([^<]*?)\s*</td>',
    re.I,
)
ROW_RE_PRE = re.compile(r'<a href="([^"?/][^"]*)">[^<]*</a>\s+(\d{4}-\d{2}-\d{2} \d{2}:\d{2})\s+(\S+)', re.I)

session = requests.Session()
session.headers["User-Agent"] = "Mozilla/5.0 (compatible; dashboard-turismo-acores/1.0)"


def month_folders(today: dt.date) -> list[str]:
    out, y, m = [], today.year, today.month
    for _ in range(MONTHS_BACK):
        out.append(f"{y}/{m:02d}/")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


def list_folder(folder: str) -> list[dict]:
    url = urljoin(BASE, folder)
    r = session.get(url, timeout=60)
    if r.status_code == 404:
        return []
    r.raise_for_status()
    rows = ROW_RE.findall(r.text) or ROW_RE_PRE.findall(r.text)
    files = []
    for href, modified, size in rows:
        name = unquote(href)
        if name.lower().endswith(SHEET_EXT):
            files.append({"folder": folder, "name": name, "url": url + href,
                          "modified": modified, "size": size})
    return files


def content_has(path: Path, needle: str) -> bool:
    import pandas as pd
    try:
        sheets = pd.read_excel(path, sheet_name=None, header=None, nrows=5)
    except Exception:  # noqa: BLE001
        return False
    return any(needle.lower() in df.astype(str).to_string().lower() for df in sheets.values())


def base_name(name: str) -> str:
    stem, ext = name.rsplit(".", 1)
    stem = re.sub(r"-\d+$", "", stem)  # WordPress acrescenta -1, -2 a duplicados
    return f"{stem}.{ext}"


def main() -> int:
    today = dt.date.today()
    catalog: list[dict] = []
    for folder in month_folders(today):
        try:
            found = list_folder(folder)
        except requests.RequestException as e:
            print(f"AVISO: falhou {folder}: {e}", file=sys.stderr)
            continue
        print(f"{folder}: {len(found)} folhas de cálculo")
        catalog.extend(found)

    if not catalog:
        print("ERRO: nenhuma listagem lida do SREA", file=sys.stderr)
        return 1

    (ROOT / "data").mkdir(exist_ok=True)
    catalog.sort(key=lambda f: (f["modified"], f["name"]), reverse=True)
    (ROOT / "data" / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=1))

    # Para cada alvo: a versão mais recente + a mais recente de cada ano anterior.
    # Cada ficheiro traz só 2 anos; a versão de dezembro do ano anterior traz o ano Y-2,
    # o que garante 3 anos de histórico mesmo numa base de dados vazia.
    chosen: dict[str, list[dict]] = {}
    for f in catalog:  # já ordenado do mais recente para o mais antigo
        for key, pat in TARGETS.items():
            if re.search(pat, f["name"], re.I):
                anos = {v["modified"][:4] for v in chosen.get(key, [])}
                if not chosen.get(key) or f["modified"][:4] not in anos:
                    chosen.setdefault(key, []).append(f)

    import shutil
    if RAW.exists():
        shutil.rmtree(RAW)
    RAW.mkdir(parents=True)
    manifest = {}
    for key, versions in sorted(chosen.items()):
        for i, f in enumerate(reversed(versions)):  # do mais antigo para o mais recente
            ext = f["name"].rsplit(".", 1)[1].lower()
            (RAW / key).mkdir(exist_ok=True)
            dest = RAW / key / f"{i:02d}_{f['modified'][:10]}.{ext}"
            r = session.get(f["url"], timeout=120)
            r.raise_for_status()
            dest.write_bytes(r.content)
            if key in CONTENT_CHECK and not content_has(dest, CONTENT_CHECK[key]):
                dest.unlink()
                print(f"ignorado {key}: {f['name']} não é o quadro esperado")
                continue
            manifest[key] = {**f, "file": f"{key}/{dest.name}"}  # fica a mais recente
            print(f"descarregado {key} <- {f['folder']}{f['name']} ({f['modified']})")

    (ROOT / "data" / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    missing = [k for k in TARGETS if k not in chosen]
    if missing:
        print("Não encontrados nesta janela:", ", ".join(missing))
    return 0


if __name__ == "__main__":
    sys.exit(main())
