"""Backtest mostrado no site.

1. Precisão do modelo (log loss 1X2) vs mercado, por época (previsões fora da amostra).
2. Estratégia de valor usada no site: odd da casa >= preço justo da Pinnacle (sem margem) × (1+vantagem),
   com odds de sexta-feira (pré-jogo) do football-data. Casas: Bet365 (casa recreativa típica) e a
   melhor odd do mercado. CLV = rendimento esperado face ao fecho da Pinnacle.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .models import markets as mk


def _devig(d: pd.DataFrame, cols: list[str]) -> np.ndarray:
    inv = 1 / d[cols].to_numpy(float)
    return inv / inv.sum(1, keepdims=True)


def _strategy(d: pd.DataFrame, sharp, close, soft, outcomes, edge) -> pd.DataFrame:
    P, C = _devig(d, sharp), _devig(d, close)
    O = d[soft].to_numpy(float)
    ev = P * O - 1
    ok = (ev >= edge) & (O >= config.VALUE_ODDS_MIN) & (O <= config.VALUE_ODDS_MAX)
    evm = np.where(ok, ev, -9)
    j = evm.argmax(1)
    bet = evm.max(1) > -9
    idx = np.arange(len(d))
    odd = O[idx, j]
    res = outcomes[idx, j]
    prof = np.where(res > 0, res * (odd - 1), res)
    clv = odd * C[idx, j] - 1
    return pd.DataFrame({"date": d["date"].to_numpy(), "season": d["season"].to_numpy(), "comp": d["comp"].to_numpy(),
                         "odd": odd, "profit": prof, "clv": clv})[bet]


def _agg(t: pd.DataFrame) -> dict:
    if t.empty:
        return {"n": 0}
    return {"n": int(len(t)), "roi": round(float(t["profit"].mean()), 4),
            "se": round(float(t["profit"].std() / np.sqrt(len(t))), 4),
            "clv": round(float(np.nanmean(t["clv"])), 4), "avg_odd": round(float(t["odd"].mean()), 2),
            "by_season": {str(k): round(float(v), 4) for k, v in t.groupby("season")["profit"].mean().items()}}


def value_strategy(df: pd.DataFrame) -> dict:
    d = df[df["season"] >= 2018].dropna(subset=["fthg", "ftag"]).reset_index(drop=True)
    hg, ag = d["fthg"].to_numpy(int), d["ftag"].to_numpy(int)
    y = np.select([hg > ag, hg == ag], [0, 1], 2)
    out_1x2 = np.where(np.arange(3)[None, :] == y[:, None], 1.0, -1.0)
    over = (hg + ag) > 2.5
    out_ou = np.c_[np.where(over, 1.0, -1.0), np.where(over, -1.0, 1.0)]
    line = d["ah_line"].to_numpy(float)
    out_ah = np.full((len(d), 2), np.nan)
    for i in np.where(~np.isnan(line))[0]:
        out_ah[i, 0] = mk.settle("ah", "home", line[i], hg[i], ag[i])
        out_ah[i, 1] = mk.settle("ah", "away", -line[i], hg[i], ag[i])

    res, curves = {}, []
    specs = [
        ("1x2", "Bet365", ["ps_h", "ps_d", "ps_a"], ["pscl_h", "pscl_d", "pscl_a"], ["b365_h", "b365_d", "b365_a"], out_1x2),
        ("1x2", "Melhor odd", ["ps_h", "ps_d", "ps_a"], ["pscl_h", "pscl_d", "pscl_a"], ["max_h", "max_d", "max_a"], out_1x2),
        ("ou", "Bet365", ["ps_o25", "ps_u25"], ["pscl_o25", "pscl_u25"], ["b365_o25", "b365_u25"], out_ou),
        ("ou", "Melhor odd", ["ps_o25", "ps_u25"], ["pscl_o25", "pscl_u25"], ["max_o25", "max_u25"], out_ou),
        ("ah", "Bet365", ["ps_ahh", "ps_aha"], ["pscl_ahh", "pscl_aha"], ["b365_ahh", "b365_aha"], out_ah),
        ("ah", "Melhor odd", ["ps_ahh", "ps_aha"], ["pscl_ahh", "pscl_aha"], ["max_ahh", "max_aha"], out_ah),
    ]
    for market, book, sharp, close, soft, outcomes in specs:
        ok = d[sharp + close + soft].notna().all(axis=1).to_numpy()
        t = _strategy(d[ok].reset_index(drop=True), sharp, close, soft, outcomes[ok], config.MIN_EDGE[market])
        res[f"{market}|{book}"] = {"market": market, "book": book, "edge": config.MIN_EDGE[market], **_agg(t)}
        if book == "Melhor odd":
            curves.append(t.assign(market=market))
    allb = pd.concat(curves).sort_values("date")
    allb["cum"] = allb["profit"].cumsum()
    step = max(len(allb) // 300, 1)
    curve = [{"t": r.date.strftime("%Y-%m-%d"), "u": round(float(r.cum), 1)} for r in allb.iloc[::step].itertuples()]
    return {"strategies": res, "combined": _agg(allb), "curve": curve}


def model_accuracy(wf_with_probs: pd.DataFrame, df: pd.DataFrame) -> dict:
    """wf_with_probs: match_id, season, q1,qX,q2 (modelo final). Compara com odds médias e Pinnacle."""
    d = wf_with_probs.merge(df[["match_id", "fthg", "ftag", "avg_h", "avg_d", "avg_a", "pscl_h", "pscl_d", "pscl_a"]], on="match_id")
    y = np.select([d.fthg > d.ftag, d.fthg == d.ftag], [0, 1], 2)
    out = {}
    for s, g in d.groupby("season"):
        idx = g.index.to_numpy()
        ok = g[["avg_h", "avg_d", "avg_a"]].notna().all(axis=1).to_numpy()
        if ok.sum() < 200:
            continue
        yy = y[idx][ok]
        Q = g[["q1", "qX", "q2"]].to_numpy()[ok]
        A = _devig(g[ok], ["avg_h", "avg_d", "avg_a"])
        out[str(s)] = {"n": int(ok.sum()),
                       "model": round(float(-np.mean(np.log(Q[np.arange(len(yy)), yy]))), 4),
                       "market": round(float(-np.mean(np.log(A[np.arange(len(yy)), yy]))), 4)}
    return out
