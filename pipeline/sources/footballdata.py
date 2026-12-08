"""football-data.co.uk: resultados, estatísticas e odds históricas das ligas nacionais."""
from __future__ import annotations

import io
import logging
from datetime import date

import pandas as pd
import requests

from .. import config

log = logging.getLogger(__name__)

# coluna normalizada -> nomes possíveis no CSV (o formato mudou em 2019/20)
ODDS_COLUMNS: dict[str, list[str]] = {
    "avg_h": ["AvgH", "BbAvH"], "avg_d": ["AvgD", "BbAvD"], "avg_a": ["AvgA", "BbAvA"],
    "max_h": ["MaxH", "BbMxH"], "max_d": ["MaxD", "BbMxD"], "max_a": ["MaxA", "BbMxA"],
    "cls_h": ["AvgCH"], "cls_d": ["AvgCD"], "cls_a": ["AvgCA"],
    "mxc_h": ["MaxCH"], "mxc_d": ["MaxCD"], "mxc_a": ["MaxCA"],
    "ps_h": ["PSH"], "ps_d": ["PSD"], "ps_a": ["PSA"],
    "pscl_h": ["PSCH"], "pscl_d": ["PSCD"], "pscl_a": ["PSCA"],
    "b365_h": ["B365H"], "b365_d": ["B365D"], "b365_a": ["B365A"],
    "avg_o25": ["Avg>2.5", "BbAv>2.5"], "avg_u25": ["Avg<2.5", "BbAv<2.5"],
    "max_o25": ["Max>2.5", "BbMx>2.5"], "max_u25": ["Max<2.5", "BbMx<2.5"],
    "cls_o25": ["AvgC>2.5"], "cls_u25": ["AvgC<2.5"],
    "ah_line": ["AHh", "BbAHh"],
    "avg_ahh": ["AvgAHH", "BbAvAHH"], "avg_aha": ["AvgAHA", "BbAvAHA"],
    "max_ahh": ["MaxAHH", "BbMxAHH"], "max_aha": ["MaxAHA", "BbMxAHA"],
    "ahc_line": ["AHCh"], "cls_ahh": ["AvgCAHH"], "cls_aha": ["AvgCAHA"],
    "mxc_ahh": ["MaxCAHH"], "mxc_aha": ["MaxCAHA"], "mxc_o25": ["MaxC>2.5"], "mxc_u25": ["MaxC<2.5"],
    # Pinnacle (referência "sharp") e Betfair Exchange
    "ps_o25": ["P>2.5"], "ps_u25": ["P<2.5"], "pscl_o25": ["PC>2.5"], "pscl_u25": ["PC<2.5"],
    "ps_ahh": ["PAHH"], "ps_aha": ["PAHA"], "pscl_ahh": ["PCAHH"], "pscl_aha": ["PCAHA"],
    "bfe_h": ["BFEH"], "bfe_d": ["BFED"], "bfe_a": ["BFEA"],
    "bfecl_h": ["BFECH"], "bfecl_d": ["BFECD"], "bfecl_a": ["BFECA"],
    "bfe_o25": ["BFE>2.5"], "bfe_u25": ["BFE<2.5"], "bfe_ahh": ["BFEAHH"], "bfe_aha": ["BFEAHA"],
    "b365_o25": ["B365>2.5"], "b365_u25": ["B365<2.5"], "b365_ahh": ["B365AHH"], "b365_aha": ["B365AHA"],
}
STAT_COLUMNS = {
    "FTHG": "fthg", "FTAG": "ftag", "HTHG": "hthg", "HTAG": "htag",
    "HS": "hs", "AS": "as_", "HST": "hst", "AST": "ast",
    "HC": "hc", "AC": "ac", "HY": "hy", "AY": "ay", "HR": "hr", "AR": "ar",
}


def season_code(start_year: int) -> str:
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def current_season(today: date | None = None) -> int:
    today = today or date.today()
    return today.year if today.month >= 7 else today.year - 1


def _get(url: str) -> bytes:
    r = requests.get(url, timeout=60)
    r.raise_for_status()
    return r.content


def _read_csv(raw: bytes) -> pd.DataFrame:
    for enc in ("utf-8-sig", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(raw), encoding=enc, on_bad_lines="skip")
        except UnicodeDecodeError:
            continue
    raise ValueError("CSV ilegível")


def download_season(fd_code: str, start_year: int, refresh: bool = False) -> pd.DataFrame | None:
    """Descarrega (ou lê da cache) uma época. As épocas terminadas ficam em cache para sempre."""
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = config.RAW_DIR / f"fd_{fd_code}_{season_code(start_year)}.csv"
    is_current = start_year >= current_season()
    if path.exists() and path.stat().st_size > 0 and not (refresh and is_current):
        raw = path.read_bytes()
    else:
        url = f"{config.FD_BASE}/{season_code(start_year)}/{fd_code}.csv"
        try:
            raw = _get(url)
        except requests.RequestException as e:
            log.warning("football-data: %s indisponível (%s)", url, e)
            return _read_csv(path.read_bytes()) if path.exists() and path.stat().st_size else None
        path.write_bytes(raw)
    if not raw.strip():
        return None
    return _read_csv(raw)


def _parse_dates(df: pd.DataFrame) -> pd.Series:
    d = pd.to_datetime(df["Date"], format="%d/%m/%Y", errors="coerce")
    short = d.isna()
    if short.any():
        d[short] = pd.to_datetime(df.loc[short, "Date"], format="%d/%m/%y", errors="coerce")
    if "Time" in df.columns:
        t = pd.to_timedelta(df["Time"].fillna("15:00").astype(str) + ":00", errors="coerce")
        d = d + t.fillna(pd.Timedelta(hours=15))
    else:
        d = d + pd.Timedelta(hours=15)
    # football-data publica as horas em hora do Reino Unido
    return d.dt.tz_localize("Europe/London", ambiguous="NaT", nonexistent="shift_forward").dt.tz_convert("UTC")


def normalise(df: pd.DataFrame, comp_key: str, season: int | None) -> pd.DataFrame:
    df = df.dropna(subset=["HomeTeam", "AwayTeam"]).copy()
    out = pd.DataFrame({
        "date": _parse_dates(df),
        "comp": comp_key,
        "season": season,
        "home": df["HomeTeam"].astype(str).str.strip(),
        "away": df["AwayTeam"].astype(str).str.strip(),
    })
    for src, dst in STAT_COLUMNS.items():
        out[dst] = pd.to_numeric(df[src], errors="coerce") if src in df.columns else float("nan")
    for dst, candidates in ODDS_COLUMNS.items():
        col = next((c for c in candidates if c in df.columns), None)
        out[dst] = pd.to_numeric(df[col], errors="coerce") if col else float("nan")
    _sanitise_odds(out)
    return out.dropna(subset=["date"]).reset_index(drop=True)


# (odd máxima, odd média de referência, rácio máximo aceitável)
_MAX_CHECKS = [
    ("max_h", "avg_h", 1.6), ("max_d", "avg_d", 1.6), ("max_a", "avg_a", 1.6),
    ("mxc_h", "cls_h", 1.6), ("mxc_d", "cls_d", 1.6), ("mxc_a", "cls_a", 1.6),
    ("max_o25", "avg_o25", 1.3), ("max_u25", "avg_u25", 1.3),
    ("max_ahh", "avg_ahh", 1.3), ("max_aha", "avg_aha", 1.3),
]


def _sanitise_odds(out: pd.DataFrame) -> None:
    """Remove odds inválidas: <= 1, e odds 'máximas' absurdamente acima da média (erros na fonte)."""
    odds_cols = [c for c in ODDS_COLUMNS if c not in ("ah_line", "ahc_line")]
    for c in odds_cols:
        out.loc[out[c] <= 1.0, c] = float("nan")
    for mx, avg, ratio in _MAX_CHECKS:
        bad = out[mx] > out[avg] * ratio
        out.loc[bad, mx] = float("nan")
    # médias também podem vir corrompidas: margem implícita fora de [0.98, 1.25] → descarta o mercado
    for cols in (("avg_h", "avg_d", "avg_a"), ("avg_ahh", "avg_aha"), ("avg_o25", "avg_u25")):
        book = sum(1 / out[c] for c in cols)
        bad = (book < 0.98) | (book > 1.25)
        for c in cols:
            out.loc[bad, c] = float("nan")


def load_all_matches(refresh_current: bool = True, first_season: int = config.FIRST_SEASON) -> pd.DataFrame:
    """Todos os jogos já disputados das 11 ligas, de 2016/17 até hoje."""
    frames = []
    for comp in config.DOMESTIC:
        for season in range(first_season, current_season() + 1):
            raw = download_season(comp.fd_code, season, refresh=refresh_current)
            if raw is None or raw.empty:
                continue
            frames.append(normalise(raw, comp.key, season))
    df = pd.concat(frames, ignore_index=True)
    df = df.dropna(subset=["fthg", "ftag"])
    df = df.sort_values(["date", "comp", "home"]).reset_index(drop=True)
    df["match_id"] = (df["comp"] + "|" + df["date"].dt.strftime("%Y-%m-%d") + "|" + df["home"] + "|" + df["away"])
    return df


def load_fixtures() -> pd.DataFrame:
    """Próximos jogos das ligas (com odds grátis) do fixtures.csv."""
    try:
        raw = _get(config.FD_FIXTURES)
    except requests.RequestException as e:
        log.warning("football-data fixtures indisponível: %s", e)
        return pd.DataFrame()
    df = _read_csv(raw)
    df.columns = [c.strip().lstrip("﻿") for c in df.columns]
    df = df[df["Div"].isin(config.COMP_BY_FD.keys())]
    frames = [normalise(g, config.COMP_BY_FD[div].key, current_season()) for div, g in df.groupby("Div")]
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
