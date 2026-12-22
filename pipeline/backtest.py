"""Teste histórico mostrado no site (só golos, previsões feitas sem olhar para o futuro).

1. `calibration`: quando o Poisson diz X%, acontece X%? Sozinho e ajustado ao preço da Pinnacle.
2. `poisson_bets`: apostar onde o Poisson vê vantagem (resultado: perde dinheiro).
3. `value`: a regra dos alertas, no mais/menos 2.5 (única linha com odds históricas). Odds pré-jogo do
   football-data; Bet365 = uma casa comum, "Melhor odd" = a melhor de todo o mercado.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import poisson

from . import config

FIRST_SEASON = 2019   # antes disto não há odds de golos da Pinnacle


def _over(line: float, total) -> np.ndarray:
    return 1 - poisson.cdf(int(line), total)


def _bins(p: np.ndarray, y: np.ndarray) -> list[dict]:
    out = []
    for lo in np.arange(0, 1, 0.1):
        s = (p >= lo) & (p < lo + 0.1)
        if s.sum() >= 200:
            out.append({"p": round(float(p[s].mean()), 4), "real": round(float(y[s].mean()), 4), "n": int(s.sum())})
    return out


def _logloss(p, y) -> float:
    return round(float(-np.mean(np.log(np.where(y, p, 1 - p).clip(1e-6)))), 4)


def calibration(d: pd.DataFrame) -> dict:
    """d: previsões + resultados, com odds de golos da Pinnacle."""
    hg, ag = d["fthg"].to_numpy(), d["ftag"].to_numpy()
    lh, la = d["lam_h"].to_numpy(), d["lam_a"].to_numpy()
    q = (1 / d["ps_o25"]) / (1 / d["ps_o25"] + 1 / d["ps_u25"])
    grid = np.linspace(0.3, 8, 7701)
    k = np.interp(q, _over(2.5, grid), grid) / (lh + la)
    markets = {f"Mais de {str(ln).replace('.', ',')}": (hg + ag > ln, lambda a, b, ln=ln: _over(ln, a + b)) for ln in config.GOAL_LINES}
    markets["Ambas marcam"] = ((hg > 0) & (ag > 0), lambda a, b: (1 - np.exp(-a)) * (1 - np.exp(-b)))
    out = {}
    for name, (y, f) in markets.items():
        pure, adj = f(lh, la), f(lh * k, la * k)
        out[name] = {"n": int(len(y)), "real": round(float(y.mean()), 4), "pred": round(float(adj.mean()), 4),
                     "ll_model": _logloss(pure, y), "ll_adjusted": _logloss(adj, y), "bins": _bins(adj, y)}
    return out


def _bet(d: pd.DataFrame, P: np.ndarray, book: str, edge: float, band: bool) -> pd.DataFrame:
    O = d[[f"{book}_o25", f"{book}_u25"]].to_numpy(float)
    C = 1 / d[["pscl_o25", "pscl_u25"]].to_numpy(float)
    C = C / C.sum(1, keepdims=True)
    ev = np.where(np.isfinite(O), P * O - 1, -9)
    if band:
        ev = np.where((O >= config.VALUE_ODDS_MIN) & (O <= config.VALUE_ODDS_MAX), ev, -9)
    j = ev.argmax(1)
    i = np.arange(len(d))
    over = (d["fthg"] + d["ftag"]).to_numpy() > 2.5
    odd = O[i, j]
    t = pd.DataFrame({"date": d["date"].to_numpy(), "season": d["season"].to_numpy(), "odd": odd,
                      "profit": np.where(over == (j == 0), odd - 1, -1.0), "clv": odd * C[i, j] - 1})
    return t[ev.max(1) >= edge]


def _agg(t: pd.DataFrame) -> dict:
    if len(t) < 2:
        return {"n": int(len(t))}
    return {"n": int(len(t)), "roi": round(float(t["profit"].mean()), 4),
            "se": round(float(t["profit"].std() / np.sqrt(len(t))), 4),
            "clv": round(float(np.nanmean(t["clv"])), 4), "avg_odd": round(float(t["odd"].mean()), 2),
            "by_season": {str(k): {"n": int(len(v)), "roi": round(float(v.mean()), 4)} for k, v in t.groupby("season")["profit"]}}


def run(wf: pd.DataFrame, df: pd.DataFrame) -> dict:
    cols = ["match_id", "fthg", "ftag", "ps_o25", "ps_u25", "pscl_o25", "pscl_u25", "b365_o25", "b365_u25", "max_o25", "max_u25"]
    d = wf.merge(df[cols], on="match_id").dropna(subset=["fthg", "ftag"])
    d = d[d["season"] >= FIRST_SEASON]
    pin = d.dropna(subset=["ps_o25", "ps_u25"]).reset_index(drop=True)
    inv = 1 / pin[["ps_o25", "ps_u25"]].to_numpy(float)
    fair = inv / inv.sum(1, keepdims=True)
    po = _over(2.5, d["lam_h"] + d["lam_a"])
    value = {name: _bet(pin, fair, b, config.EDGE_LINE, True) for name, b in (("Bet365", "b365"), ("Melhor odd", "max"))}
    best = value["Melhor odd"].sort_values("date")
    cum = best["profit"].cumsum()
    step = max(len(best) // 300, 1)
    return {"seasons": [int(d["season"].min()), int(d["season"].max())], "matches": int(len(d)),
            "calibration": calibration(pin),
            "poisson_bets": {name: _agg(_bet(d, np.c_[po, 1 - po], b, 0.05, False)) for name, b in (("Bet365", "b365"), ("Melhor odd", "max"))},
            "value": {name: _agg(t) for name, t in value.items()},
            "curve": [{"t": t.strftime("%Y-%m-%d"), "u": round(float(u), 1)} for t, u in list(zip(best["date"], cum))[::step]]}
