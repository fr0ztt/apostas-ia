"""Elo próprio para as ligas nacionais (estilo World Football Elo).

- vantagem de jogar em casa em pontos Elo
- multiplicador pela margem de vitória
- equipas novas (promovidas) entram com a média da liga menos uma penalização
- regressão de 20% à média da liga no início de cada época
"""
from __future__ import annotations

import numpy as np
import pandas as pd

K = 20.0
HFA = 65.0
NEW_TEAM_PENALTY = 60.0
SEASON_REGRESSION = 0.2
TIER_BASE = {1: 1500.0, 2: 1350.0}


def expected(diff: float | np.ndarray) -> float | np.ndarray:
    return 1.0 / (1.0 + 10 ** (-np.asarray(diff) / 400.0))


def _gd_mult(gd: int) -> float:
    gd = abs(gd)
    if gd <= 1:
        return 1.0
    if gd == 2:
        return 1.5
    return (11.0 + gd) / 8.0


def run_elo(df: pd.DataFrame, tiers: dict[str, int]) -> tuple[pd.DataFrame, dict[str, float]]:
    """Percorre os jogos por ordem cronológica. Devolve elo_h/elo_a ANTES de cada jogo e os ratings finais."""
    df = df.sort_values("date")
    ratings: dict[str, float] = {}
    team_comp: dict[str, str] = {}
    team_season: dict[str, int] = {}
    pre_h = np.empty(len(df))
    pre_a = np.empty(len(df))

    def comp_mean(comp: str) -> float:
        vals = [ratings[t] for t, c in team_comp.items() if c == comp]
        return float(np.mean(vals)) if vals else TIER_BASE.get(tiers.get(comp, 1), 1500.0)

    for i, row in enumerate(df[["comp", "season", "home", "away", "fthg", "ftag"]].itertuples(index=False)):
        comp, season, home, away, hg, ag = row
        for t in (home, away):
            if t not in ratings:
                ratings[t] = comp_mean(comp) - NEW_TEAM_PENALTY
            elif team_season.get(t) != season:
                if team_comp.get(t) != comp:
                    # mudou de divisão: aproxima-se do nível da nova liga
                    promoted = tiers.get(comp, 1) < tiers.get(team_comp[t], 1)
                    target = comp_mean(comp) + (-NEW_TEAM_PENALTY if promoted else NEW_TEAM_PENALTY)
                    ratings[t] = 0.5 * ratings[t] + 0.5 * target
                m = comp_mean(comp)
                ratings[t] = ratings[t] + SEASON_REGRESSION * (m - ratings[t])
            team_comp[t] = comp
            team_season[t] = season
        rh, ra = ratings[home], ratings[away]
        pre_h[i], pre_a[i] = rh, ra
        if np.isnan(hg) or np.isnan(ag):
            continue
        e = expected(rh + HFA - ra)
        s = 1.0 if hg > ag else 0.5 if hg == ag else 0.0
        delta = K * _gd_mult(int(hg - ag)) * (s - e)
        ratings[home] = rh + delta
        ratings[away] = ra - delta

    out = pd.DataFrame({"elo_h": pre_h, "elo_a": pre_a}, index=df.index)
    return out, ratings
