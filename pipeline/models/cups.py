"""Modelo para jogos das taças europeias.

Força de cada equipa em escala Elo comparável entre países:
  - ClubElo (todas as equipas europeias), e
  - para equipas das nossas 6 ligas, o rating ataque+defesa do nosso modelo convertido para a
    escala ClubElo por regressão dentro do país; as duas estimativas são combinadas 50/50.
Da diferença de Elo (com vantagem casa calibrada no histórico do openfootball) tira-se a
pontuação esperada E, e os golos esperados (λ casa, λ fora) são escolhidos para que um modelo
de Poisson reproduza E com o total médio de golos da competição.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import brentq

from ..names import TeamMap, match
from .markets import score_matrix
from .ratings import Ratings

log = logging.getLogger(__name__)
DEFAULT_TOTALS = {"UCL": 3.1, "UEL": 2.9, "UECL": 2.85}
DEFAULT_HFA = 50.0
OUR_COUNTRIES = {"ENG", "ESP", "GER", "ITA", "FRA", "POR"}


@dataclass
class CupCalibration:
    totals: dict[str, float]
    hfa: float


def calibrate(results: pd.DataFrame | None) -> CupCalibration:
    if results is None or len(results) < 300:
        return CupCalibration(DEFAULT_TOTALS.copy(), DEFAULT_HFA)
    tot = (results["hg"] + results["ag"]).groupby(results["comp"]).mean().to_dict()
    pts = np.where(results["hg"] > results["ag"], 1, np.where(results["hg"] == results["ag"], 0.5, 0)).mean()
    hfa = float(400 * np.log10(pts / (1 - pts)))
    return CupCalibration({k: float(tot.get(k, v)) for k, v in DEFAULT_TOTALS.items()}, hfa)


def lambdas_from_expectation(e: float, total: float) -> tuple[float, float]:
    """λ casa/fora com soma `total` cuja pontuação esperada (V + E/2) é `e`."""
    def f(s):
        m = score_matrix((total + s) / 2, (total - s) / 2)
        return float(np.tril(m, -1).sum() + 0.5 * np.trace(m)) - e
    lo, hi = -total + 0.05, total - 0.05
    if f(lo) > 0:
        s = lo
    elif f(hi) < 0:
        s = hi
    else:
        s = brentq(f, lo, hi, xtol=1e-4)
    return (total + s) / 2, (total - s) / 2


class CupModel:
    def __init__(self, clubelo: pd.DataFrame | None, team_map: TeamMap,
                 domestic: dict[str, Ratings], calib: CupCalibration):
        self.elo = clubelo
        self.tm = team_map
        self.domestic = domestic
        self.calib = calib
        self.fd_to_elo: dict[str, float] = {}       # nome football-data → ClubElo
        self.country_fit: dict[str, tuple[float, float]] = {}
        if clubelo is not None:
            self._link_clubelo()

    def _link_clubelo(self) -> None:
        for cc, fd_teams in self.tm.fd_by_country.items():
            sub = self.elo[self.elo["Country"] == cc]
            names = sub["Club"].tolist()
            for fd in fd_teams:
                hit = match(fd, names, threshold=0.75)
                if hit:
                    self.fd_to_elo[fd] = float(sub.loc[sub["Club"] == hit, "Elo"].iloc[0])
            r = self.domestic.get(cc)
            if r is None:
                continue
            xs, ys = [], []
            for fd, e in self.fd_to_elo.items():
                if fd in fd_teams and fd in r.attack and r.n_games.get(fd, 0) > 10:
                    xs.append(r.attack[fd] + r.defence[fd]); ys.append(e)
            if len(xs) >= 10:
                b, a = np.polyfit(xs, ys, 1)
                self.country_fit[cc] = (float(a), float(b))

    def team_strength(self, oa_name: str) -> tuple[float | None, str]:
        """Elo efetivo e a origem ('clubelo', 'modelo', 'clubelo+modelo')."""
        fd, cc = self.tm.cup(oa_name)
        estimates, src = [], []
        if fd is not None:
            if fd in self.fd_to_elo:
                estimates.append(self.fd_to_elo[fd]); src.append("clubelo")
            r = self.domestic.get(cc)
            if cc in self.country_fit and r is not None and fd in r.attack:
                a, b = self.country_fit[cc]
                estimates.append(a + b * (r.attack[fd] + r.defence[fd])); src.append("modelo")
        elif self.elo is not None:
            foreign = self.elo[~self.elo["Country"].isin(OUR_COUNTRIES)]
            hit = match(oa_name, foreign["Club"].tolist(), threshold=0.8)
            if hit:
                estimates.append(float(foreign.loc[foreign["Club"] == hit, "Elo"].iloc[0])); src.append("clubelo")
        if not estimates:
            return None, ""
        return float(np.mean(estimates)), "+".join(src)

    def predict(self, comp: str, home: str, away: str) -> dict | None:
        eh, sh = self.team_strength(home)
        ea, sa = self.team_strength(away)
        if eh is None or ea is None:
            return None
        e = 1.0 / (1.0 + 10 ** (-(eh + self.calib.hfa - ea) / 400.0))
        lh, la = lambdas_from_expectation(e, self.calib.totals.get(comp, 2.9))
        return {"lam_h": lh, "lam_a": la, "elo_h": eh, "elo_a": ea, "source": f"{sh} / {sa}"}
