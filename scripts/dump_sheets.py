"""Converte cada folha de cada ficheiro em data/raw/ para CSV em data/sheets/.

Serve para inspecionar a estrutura e como entrada dos parsers.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "sheets"


def slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")[:60]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.csv"):
        old.unlink()
    index = {}
    files = [(d.name, f) for d in sorted(RAW.iterdir()) if d.is_dir() for f in sorted(d.iterdir())]
    for key, f in files:
        versao = f.stem
        try:
            if f.suffix.lower() == ".csv":
                sheets = {"csv": pd.read_csv(f, header=None, sep=None, engine="python", encoding="latin-1")}
            else:
                sheets = pd.read_excel(f, sheet_name=None, header=None)
        except Exception as e:  # noqa: BLE001
            print(f"AVISO: não consegui ler {f.name}: {e}", file=sys.stderr)
            continue
        index.setdefault(key, [])
        for name, df in sheets.items():
            df = df.dropna(how="all").dropna(axis=1, how="all")
            out = OUT / f"{key}__{versao}__{slug(str(name))}.csv"
            df.to_csv(out, index=False, header=False)
            index[key].append({"sheet": str(name), "versao": versao, "csv": out.name, "shape": list(df.shape)})
            print(f"{key} / {name}: {df.shape}")
    (ROOT / "data" / "sheets_index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
