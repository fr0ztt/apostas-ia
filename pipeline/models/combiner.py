"""Combinador LightGBM: junta Poisson/Dixon-Coles, Elo, forma, remates e cantos numa probabilidade 1X2.

No backtest (2020–2026) melhorou o log loss do Poisson sozinho em todas as épocas; a mistura final
é 70% LightGBM + 30% Poisson. A matriz de resultados é reescalada para respeitar o 1X2 combinado.
"""
from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from .markets import score_matrix

FEATS = ["p1", "pX", "p2", "pO25", "lam_h", "lam_a", "lam_sum", "lam_diff", "elo_diff", "elo_exp", "elo_h", "elo_a",
         "n_h", "n_a", "h_gf_ewm", "h_ga_ewm", "a_gf_ewm", "a_ga_ewm", "h_sotf_ewm", "h_sota_ewm", "a_sotf_ewm",
         "a_sota_ewm", "h_sf_ewm", "a_sf_ewm", "h_cf_ewm", "a_cf_ewm", "h_pts_ewm", "a_pts_ewm", "h_pts_venue_ewm",
         "a_pts_venue_ewm", "h_rest", "a_rest", "d_sotf", "d_sota", "d_pts", "tier", "comp_code"]
PARAMS = dict(objective="multiclass", num_class=3, learning_rate=0.03, num_leaves=15, min_data_in_leaf=200,
              feature_fraction=0.7, bagging_fraction=0.8, bagging_freq=1, lambda_l2=10, verbose=-1, seed=7)
LGBM_WEIGHT = 0.7


def add_poisson_features(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    probs = np.array([_probs(r.lam_h, r.lam_a, r.rho) for r in d[["lam_h", "lam_a", "rho"]].itertuples(index=False)])
    d[["p1", "pX", "p2", "pO25"]] = probs
    d["lam_sum"] = d["lam_h"] + d["lam_a"]
    d["lam_diff"] = d["lam_h"] - d["lam_a"]
    return d


def _probs(lh, la, rho):
    m = score_matrix(lh, la, rho)
    tot = np.add.outer(np.arange(m.shape[0]), np.arange(m.shape[1]))
    return np.tril(m, -1).sum(), np.trace(m), np.triu(m, 1).sum(), m[tot > 2.5].sum()


def train_combiner(train: pd.DataFrame, y: np.ndarray) -> lgb.Booster:
    """train: walk-forward + features (fora da amostra); y: 0=casa,1=empate,2=fora."""
    seasons = sorted(train["season"].unique())
    va = train["season"] == seasons[-1]
    b = lgb.train(PARAMS, lgb.Dataset(train.loc[~va, FEATS], y[~va.to_numpy()]), 2000,
                  valid_sets=[lgb.Dataset(train.loc[va, FEATS], y[va.to_numpy()])],
                  callbacks=[lgb.early_stopping(100, verbose=False)])
    n = max(b.best_iteration, 50)
    return lgb.train(PARAMS, lgb.Dataset(train[FEATS], y), n)


def blended_1x2(booster: lgb.Booster | None, rows: pd.DataFrame) -> np.ndarray:
    pois = rows[["p1", "pX", "p2"]].to_numpy()
    if booster is None:
        return pois
    return LGBM_WEIGHT * booster.predict(rows[FEATS]) + (1 - LGBM_WEIGHT) * pois


def blend_matrix(m: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Reescala as regiões casa/empate/fora da matriz para as probabilidades `target`."""
    m = m.copy()
    low, diag, up = np.tril(np.ones_like(m), -1) > 0, np.eye(m.shape[0], m.shape[1]) > 0, np.triu(np.ones_like(m), 1) > 0
    for mask, t in ((low, target[0]), (diag, target[1]), (up, target[2])):
        s = m[mask].sum()
        if s > 0:
            m[mask] *= t / s
    return m / m.sum()
