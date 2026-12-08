"""openfootball: resultados históricos da Champions/Liga Europa/Conferência (para calibrar o modelo das taças)."""
from __future__ import annotations

import logging
import re

import pandas as pd
import requests

from .. import config

log = logging.getLogger(__name__)
SEASONS = ["2019-20", "2020-21", "2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
FILES = {"cl": "UCL", "el": "UEL", "conf": "UECL"}
LINE = re.compile(r"^\s*(?:\d{1,2}[:.]\d{2}\s+)?(?P<home>.+?)\s+\((?P<hcc>[A-Z]{3})\)\s+v\s+(?P<away>.+?)\s+\((?P<acc>[A-Z]{3})\)\s+(?P<hg>\d+)-(?P<ag>\d+)(?P<rest>.*)$")


def _fetch(season: str, fname: str) -> str | None:
    path = config.RAW_DIR / f"of_{season}_{fname}.txt"
    if path.exists() and season < "2025-26":
        return path.read_text(encoding="utf-8")
    try:
        r = requests.get(f"{config.OPENFOOTBALL_BASE}/{season}/{fname}.txt", timeout=30)
        if r.status_code == 404:
            return None
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning("openfootball %s/%s: %s", season, fname, e)
        return path.read_text(encoding="utf-8") if path.exists() else None
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(r.text, encoding="utf-8")
    return r.text


def parse(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        m = LINE.match(line)
        if not m:
            continue
        rest = m.group("rest").lower()
        if "a.e.t" in rest or "pen" in rest:  # prolongamento: não é resultado dos 90 minutos
            continue
        rows.append({"home": m.group("home").strip(), "home_cc": m.group("hcc"),
                     "away": m.group("away").strip(), "away_cc": m.group("acc"),
                     "hg": int(m.group("hg")), "ag": int(m.group("ag"))})
    return rows


def load_cup_results() -> pd.DataFrame:
    rows = []
    for season in SEASONS:
        for fname, comp in FILES.items():
            text = _fetch(season, fname)
            if not text:
                continue
            for r in parse(text):
                r.update(comp=comp, season=season)
                rows.append(r)
    return pd.DataFrame(rows)
