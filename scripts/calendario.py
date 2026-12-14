"""Lê o calendário público de divulgações do SREA (Google Calendar, formato ICS).

Escreve data/calendario.json com todas as divulgações e, se GITHUB_OUTPUT existir,
diz ao workflow se há motivo para recolher hoje:
  recolher=true  se houve divulgação relevante (turismo/transportes) nos últimos 3 dias,
                 se é segunda-feira (verificação de segurança semanal),
                 ou se o workflow foi lançado à mão.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path

import requests

ICS_URL = "https://calendar.google.com/calendar/ical/srea.skype%40gmail.com/public/basic.ics"
ROOT = Path(__file__).resolve().parent.parent
RELEVANTE = re.compile(r"(tur[ií]st|hotel|alojamento|dormida|h[oó]spede|passageir|transport|aeroport|portos|mercadorias)", re.I)


def unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        if raw.startswith((" ", "\t")) and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def parse_ics(text: str) -> list[dict]:
    events, cur = [], None
    for line in unfold(text):
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT" and cur is not None:
            events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key, val = line.split(":", 1)
            key = key.split(";", 1)[0]
            val = val.replace("\\,", ",").replace("\\;", ";").replace("\\n", " ").strip()
            cur[key] = val
    out = []
    for e in events:
        m = re.match(r"(\d{4})(\d{2})(\d{2})", e.get("DTSTART", ""))
        if not m:
            continue
        titulo = e.get("SUMMARY", "")
        out.append({
            "data": f"{m.group(1)}-{m.group(2)}-{m.group(3)}",
            "titulo": titulo,
            "descricao": e.get("DESCRIPTION", "")[:300],
            "relevante": bool(RELEVANTE.search(titulo + " " + e.get("DESCRIPTION", ""))),
        })
    out.sort(key=lambda x: (x["data"], x["titulo"]))
    return out


def escrever_csv(eventos: list[dict], hoje: dt.date) -> None:
    """data/calendario.csv para o Supabase (fonte CAL-SREA): o painel mostra as próximas divulgações.
    serie = título (e período a que se refere), periodo = data AAAA-MM-DD, valor = 1 se é de turismo/transportes."""
    import csv
    desde = (hoje - dt.timedelta(days=45)).isoformat()
    linhas, vistos = [], set()
    for e in eventos:
        if e["data"] < desde:
            continue
        serie = e["titulo"] + (f" ({e['descricao']})" if e["descricao"] else "")
        k = (serie, e["data"])
        if k in vistos:
            continue
        vistos.add(k)
        linhas.append({"fonte": "CAL-SREA", "folha": "Divulgações", "serie": serie[:200], "periodo": e["data"],
                       "valor": 1 if e["relevante"] else 0})
    with open(ROOT / "data" / "calendario.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["fonte", "folha", "serie", "periodo", "valor"])
        w.writeheader()
        w.writerows(linhas)
    (ROOT / "data" / "calendario_manifest.json").write_text(json.dumps(
        {"CAL-SREA": {"name": "Calendário de divulgações do SREA", "url": ICS_URL, "modified": hoje.isoformat()}},
        ensure_ascii=False, indent=1))


def main() -> int:
    hoje = dt.date.today()
    eventos: list[dict] = []
    try:
        r = requests.get(ICS_URL, timeout=60)
        r.raise_for_status()
        eventos = parse_ics(r.text)
        (ROOT / "data").mkdir(exist_ok=True)
        (ROOT / "data" / "calendario.json").write_text(json.dumps(eventos, ensure_ascii=False, indent=1))
        print(f"{len(eventos)} divulgações no calendário; relevantes: {sum(e['relevante'] for e in eventos)}")
        escrever_csv(eventos, hoje)
    except requests.RequestException as e:
        print(f"AVISO: calendário indisponível ({e}); recolho por segurança", file=sys.stderr)

    janela = {(hoje - dt.timedelta(days=d)).isoformat() for d in range(0, 4)}
    recentes = [e for e in eventos if e["relevante"] and e["data"] in janela]
    proximas = [e for e in eventos if e["relevante"] and e["data"] > hoje.isoformat()][:5]
    for e in recentes:
        print("divulgação recente:", e["data"], e["titulo"])
    for e in proximas:
        print("próxima:", e["data"], e["titulo"])

    manual = os.environ.get("GITHUB_EVENT_NAME") in ("workflow_dispatch", "push")
    recolher = manual or bool(recentes) or hoje.weekday() == 0 or not eventos
    print("recolher =", recolher)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            fh.write(f"recolher={'true' if recolher else 'false'}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
