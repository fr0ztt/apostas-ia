"""Ratings de ataque/defesa por equipa (regressão de Poisson ponderada no tempo, estilo Dixon-Coles).

log(λ_casa) = μ_liga + vc_liga + ataque_casa - defesa_fora
log(λ_fora) = μ_liga            + ataque_fora - defesa_casa

As duas divisões do mesmo país são ajustadas em conjunto (as equipas promovidas/despromovidas
ligam as escalas), por isso uma equipa da 2.ª divisão fica comparável com a 1.ª.
O mesmo modelo serve para golos (tempo inteiro) e cantos.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.optimize import minimize, minimize_scalar

from .. import config


@dataclass
class Ratings:
    attack: dict[str, float]
    defence: dict[str, float]
    mu: dict[str, float]              # intercepto por liga
    home: dict[str, float]            # vantagem casa por liga (log)
    rho: float = 0.0                  # correlação Dixon-Coles (só golos)
    dispersion: dict[str, float] = field(default_factory=dict)  # variância/média (cantos)
    n_games: dict[str, float] = field(default_factory=dict)     # nº efetivo de jogos por equipa

    def lambdas(self, comp: str, home: str, away: str) -> tuple[float, float]:
        a_h, d_h = self.attack.get(home, 0.0), self.defence.get(home, 0.0)
        a_a, d_a = self.attack.get(away, 0.0), self.defence.get(away, 0.0)
        mu, hm = self.mu.get(comp, np.mean(list(self.mu.values()))), self.home.get(comp, 0.25)
        return float(np.exp(mu + hm + a_h - d_a)), float(np.exp(mu + a_a - d_h))

    def knows(self, team: str) -> bool:
        return team in self.attack


def time_weights(dates: pd.Series, as_of: pd.Timestamp, half_life: float | None = None) -> np.ndarray:
    half_life = half_life or config.DECAY_HALF_LIFE_DAYS
    age = (as_of - dates).dt.total_seconds().to_numpy() / 86400.0
    return np.power(0.5, np.clip(age, 0, None) / half_life)


def fit_ratings(
    df: pd.DataFrame,
    as_of: pd.Timestamp,
    home_goals: str = "fthg",
    away_goals: str = "ftag",
    ridge: float = 2.0,
    estimate_rho: bool = True,
    init: Ratings | None = None,
) -> Ratings:
    """Ajusta ratings com os jogos anteriores a `as_of` (dentro da janela configurada)."""
    m = df[(df["date"] < as_of) & (df["date"] >= as_of - pd.Timedelta(days=config.RATINGS_WINDOW_DAYS))]
    m = m.dropna(subset=[home_goals, away_goals])
    if m.empty:
        raise ValueError("sem jogos para ajustar")

    teams = pd.Index(sorted(set(m["home"]) | set(m["away"])))
    comps = pd.Index(sorted(m["comp"].unique()))
    hi, ai = teams.get_indexer(m["home"]), teams.get_indexer(m["away"])
    ci = comps.get_indexer(m["comp"])
    yh, ya = m[home_goals].to_numpy(float), m[away_goals].to_numpy(float)
    w = time_weights(m["date"], as_of)
    nt, nc = len(teams), len(comps)

    # parâmetros: [ataque(nt), defesa(nt), mu(nc), casa(nc)]
    def unpack(x):
        return x[:nt], x[nt:2 * nt], x[2 * nt:2 * nt + nc], x[2 * nt + nc:]

    def f(x):
        att, de, mu, hm = unpack(x)
        lh = np.exp(mu[ci] + hm[ci] + att[hi] - de[ai])
        la = np.exp(mu[ci] + att[ai] - de[hi])
        nll = np.sum(w * (lh - yh * np.log(lh))) + np.sum(w * (la - ya * np.log(la)))
        nll += 0.5 * ridge * (np.sum(att ** 2) + np.sum(de ** 2))
        gh, ga = w * (lh - yh), w * (la - ya)
        g_att = np.bincount(hi, gh, nt) + np.bincount(ai, ga, nt) + ridge * att
        g_de = -np.bincount(ai, gh, nt) - np.bincount(hi, ga, nt) + ridge * de
        g_mu = np.bincount(ci, gh + ga, nc)
        g_hm = np.bincount(ci, gh, nc)
        return nll, np.concatenate([g_att, g_de, g_mu, g_hm])

    x0 = np.zeros(2 * nt + 2 * nc)
    base = np.log(max((np.average(yh, weights=w) + np.average(ya, weights=w)) / 2, 0.05))
    x0[2 * nt:2 * nt + nc] = base
    x0[2 * nt + nc:] = 0.2
    if init is not None:
        for k, t in enumerate(teams):
            x0[k] = init.attack.get(t, 0.0)
            x0[nt + k] = init.defence.get(t, 0.0)
        for k, c in enumerate(comps):
            x0[2 * nt + k] = init.mu.get(c, base)
            x0[2 * nt + nc + k] = init.home.get(c, 0.2)
    res = minimize(f, x0, jac=True, method="L-BFGS-B", options={"maxiter": 500})
    att, de, mu, hm = unpack(res.x)

    r = Ratings(
        attack=dict(zip(teams, att)), defence=dict(zip(teams, de)),
        mu=dict(zip(comps, mu)), home=dict(zip(comps, hm)),
        n_games=dict(zip(teams, np.bincount(hi, w, nt) + np.bincount(ai, w, nt))),
    )
    lh = np.exp(mu[ci] + hm[ci] + att[hi] - de[ai])
    la = np.exp(mu[ci] + att[ai] - de[hi])
    if estimate_rho:
        r.rho = _fit_rho(yh, ya, lh, la, w)
    # dispersão (variância/média) por liga — usada nos cantos (binomial negativa)
    for k, c in enumerate(comps):
        sel = ci == k
        resid = np.concatenate([(yh[sel] - lh[sel]) ** 2 / lh[sel], (ya[sel] - la[sel]) ** 2 / la[sel]])
        ww = np.concatenate([w[sel], w[sel]])
        r.dispersion[c] = float(max(1.0, np.average(resid, weights=ww)))
    return r


def _dc_tau(x, y, lh, la, rho):
    t = np.ones_like(lh)
    t = np.where((x == 0) & (y == 0), 1 - lh * la * rho, t)
    t = np.where((x == 0) & (y == 1), 1 + lh * rho, t)
    t = np.where((x == 1) & (y == 0), 1 + la * rho, t)
    t = np.where((x == 1) & (y == 1), 1 - rho, t)
    return t


def _fit_rho(x, y, lh, la, w) -> float:
    low = (x <= 1) & (y <= 1)

    def nll(rho):
        t = _dc_tau(x[low], y[low], lh[low], la[low], rho)
        if np.any(t <= 0):
            return 1e12
        return -np.sum(w[low] * np.log(t))

    return float(minimize_scalar(nll, bounds=(-0.25, 0.25), method="bounded").x)
