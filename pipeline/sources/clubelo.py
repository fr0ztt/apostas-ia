"""ClubElo (api.clubelo.com): rating Elo de todos os clubes europeus, comparável entre países.

Formato do CSV: Rank,Club,Country,Level,Elo,From,To  (ex.: "1,Man City,ENG,1,2010.5,2026-12-01,2026-12-08").
O serviço só responde por HTTP. Se falhar, usa a última cópia guardada; se não houver, devolve None.
"""
from __future__ import annotations

import io
import logging
from datetime import date

import pandas as pd
import requests

from .. import config

log = logging.getLogger(__name__)


def load_ratings(day: date | None = None) -> pd.DataFrame | None:
    day = day or date.today()
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = config.RAW_DIR / f"clubelo_{day.isoformat()}.csv"
    text = None
    if path.exists():
        text = path.read_text(encoding="utf-8")
    else:
        try:
            r = requests.get(f"{config.CLUBELO_BASE}/{day.isoformat()}", timeout=30)
            r.raise_for_status()
            text = r.text
            if "Club" in text.splitlines()[0]:
                path.write_text(text, encoding="utf-8")
        except (requests.RequestException, IndexError) as e:
            log.warning("ClubElo indisponível (%s); a usar cópia anterior se existir", e)
            older = sorted(config.RAW_DIR.glob("clubelo_*.csv"))
            text = older[-1].read_text(encoding="utf-8") if older else None
    if not text:
        return None
    try:
        df = pd.read_csv(io.StringIO(text))
        df = df[["Club", "Country", "Level", "Elo"]].dropna()
        return df if len(df) > 100 else None
    except (ValueError, KeyError) as e:
        log.warning("ClubElo: formato inesperado (%s)", e)
        return None
