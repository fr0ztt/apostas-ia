"""Previsões fora da amostra para todos os jogos históricos (sem olhar para o futuro).

Para cada país e cada semana: ajusta os ratings (golos e cantos) com os jogos anteriores a
segunda-feira dessa semana e prevê os jogos da semana. É a base do backtest e do treino do
combinador LightGBM.
"""
from __future__ import annotations

import logging
import pickle

import numpy as np
import pandas as pd

from . import config
from .models.ratings import Ratings, fit_ratings

log = logging.getLogger(__name__)
CACHE = config.DATA_DIR / "cache" / "walkforward.pkl"


def country_of(comp: str) -> str:
    return comp[:3]


def ht_ratios(hist: pd.DataFrame) -> dict[str, tuple[float, float]]:
    """Fração dos golos marcados na 1.ª parte, por liga (casa, fora)."""
    out = {}
    for comp, g in hist.dropna(subset=["hthg", "htag"]).groupby("comp"):
        g = g.tail(1500)
        out[comp] = (g["hthg"].sum() / max(g["fthg"].sum(), 1), g["htag"].sum() / max(g["ftag"].sum(), 1))
    return out


def predict_frame(target: pd.DataFrame, goals: Ratings, corners: Ratings | None,
                  ratios: dict[str, tuple[float, float]]) -> pd.DataFrame:
    rows = []
    for r in target.itertuples(index=False):
        lh, la = goals.lambdas(r.comp, r.home, r.away)
        ch = ca = disp = np.nan
        if corners is not None:
            ch, ca = corners.lambdas(r.comp, r.home, r.away)
            disp = corners.dispersion.get(r.comp, 1.3)
        rh, ra = ratios.get(r.comp, (0.44, 0.45))
        rows.append({
            "match_id": r.match_id, "lam_h": lh, "lam_a": la, "rho": goals.rho,
            "ht_ratio_h": rh, "ht_ratio_a": ra, "cor_h": ch, "cor_a": ca, "cor_disp": disp,
            "n_h": goals.n_games.get(r.home, 0.0), "n_a": goals.n_games.get(r.away, 0.0),
            "att_h": goals.attack.get(r.home, 0.0), "def_h": goals.defence.get(r.home, 0.0),
            "att_a": goals.attack.get(r.away, 0.0), "def_a": goals.defence.get(r.away, 0.0),
        })
    return pd.DataFrame(rows)


def run(df: pd.DataFrame, start: str = "2018-07-01", use_cache: bool = True) -> pd.DataFrame:
    """df: jogos normalizados (football-data). Devolve previsões semanais fora da amostra."""
    if use_cache and CACHE.exists():
        cached = pickle.loads(CACHE.read_bytes())
        done = set(cached["match_id"])
        todo_start = cached["date"].max() - pd.Timedelta(days=14) if len(cached) else pd.Timestamp(start, tz="UTC")
        cached = cached[cached["date"] < todo_start]
        new = _run(df, todo_start)
        out = pd.concat([cached, new[~new["match_id"].isin(set(cached["match_id"]))]], ignore_index=True)
        log.info("walk-forward: %d em cache, %d novos", len(done), len(new))
    else:
        out = _run(df, pd.Timestamp(start, tz="UTC"))
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_bytes(pickle.dumps(out))
    return out


def _run(df: pd.DataFrame, start: pd.Timestamp) -> pd.DataFrame:
    frames = []
    df = df.copy()
    df["country"] = df["comp"].map(country_of)
    for country, cdf in df.groupby("country"):
        cdf = cdf.sort_values("date")
        weeks = pd.date_range(start.normalize() - pd.Timedelta(days=start.weekday()),
                              cdf["date"].max() + pd.Timedelta(days=7), freq="7D")
        g_prev = c_prev = None
        for wk_start, wk_end in zip(weeks[:-1], weeks[1:]):
            target = cdf[(cdf["date"] >= wk_start) & (cdf["date"] < wk_end)]
            if target.empty:
                continue
            hist = cdf[cdf["date"] < wk_start]
            g_prev = fit_ratings(hist, wk_start, init=g_prev)
            hist_c = hist.dropna(subset=["hc", "ac"])
            c_prev = fit_ratings(hist_c, wk_start, "hc", "ac", ridge=4.0, estimate_rho=False, init=c_prev) \
                if len(hist_c) > 300 else None
            p = predict_frame(target, g_prev, c_prev, ht_ratios(hist))
            frames.append(p)
        log.info("walk-forward %s concluído", country)
    out = pd.concat(frames, ignore_index=True)
    meta = df[["match_id", "date", "comp", "season", "home", "away"]]
    return meta.merge(out, on="match_id", how="inner")
