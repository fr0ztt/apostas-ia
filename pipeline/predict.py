"""Previsões de golos dos próximos jogos: probabilidades do Poisson, preço justo, odd mínima e alertas.

1. O Poisson dá os golos esperados de cada equipa.
2. Se a Pinnacle tiver preço para os golos, o total esperado é ajustado a esse preço (mais certeiro do que o
   modelo sozinho em todos os mercados testados). Daí saem a odd justa e a odd mínima de cada linha.
3. Há alerta quando uma casa paga a odd mínima ou mais. Sem preço da Pinnacle mostramos só probabilidades:
   apostar com base no Poisson sozinho perdeu dinheiro no teste histórico.
"""
from __future__ import annotations

import logging
import math

import numpy as np

from . import config
from .models import markets as mk
from .models.cups import CupModel
from .models.ratings import Ratings
from .names import TeamMap
from .sources.oddsapi import parse_time, parse_totals

log = logging.getLogger(__name__)

# casas recreativas com odds de golos no The Odds API (a Pinnacle serve só de referência)
SOFT_BOOKS = {
    "betclic_fr": "Betclic (FR)", "sport888": "888sport", "williamhill": "William Hill", "unibet_fr": "Unibet",
    "unibet_nl": "Unibet", "unibet_se": "Unibet", "winamax_fr": "Winamax", "winamax_de": "Winamax",
    "pmu_fr": "PMU", "leovegas_se": "LeoVegas", "betsson": "Betsson", "nordicbet": "NordicBet",
    "tipico_de": "Tipico", "codere_it": "Codere", "coolbet": "Coolbet",
}


def devig(odds: tuple[float, float]) -> tuple[float, float]:
    a, b = 1 / odds[0], 1 / odds[1]
    return a / (a + b), b / (a + b)


def kelly(p: float, odd: float) -> float:
    ev = p * odd - 1
    return round(min(config.KELLY_CAP, config.KELLY_FRACTION * ev / (odd - 1)), 4) if odd > 1 and ev > 0 else 0.0


def _r(x, n=4):
    return None if x is None or math.isnan(x) or math.isinf(x) else round(float(x), n)


def _ceil(odd: float) -> float:
    """A odd mínima arredonda para cima: nunca promete valor que não existe."""
    return math.ceil(round(odd * 100, 6)) / 100


def fmt(line: float) -> str:
    return f"{line:g}".replace(".", ",")


# ------------------------------------------------------------------ golos esperados
def model_goals(comp: str, fd_home: str | None, fd_away: str | None, ratings: dict[str, Ratings],
                cup: CupModel | None, oa_home: str, oa_away: str) -> tuple[float, float] | None:
    """Golos esperados (casa, fora) do Poisson, ou None se não conhecemos as equipas."""
    c = config.COMP_BY_KEY[comp]
    if c.tier > 0:
        r = ratings.get(c.country)
        if r is None or not fd_home or not fd_away or not (r.knows(fd_home) and r.knows(fd_away)):
            return None
        return r.lambdas(comp, fd_home, fd_away)
    pred = cup.predict(comp, oa_home, oa_away) if cup else None
    return (pred["lam_h"], pred["lam_a"]) if pred else None


def main_line(pin: dict[float, tuple[float, float]]) -> float | None:
    """Linha principal da Pinnacle: a mais equilibrada."""
    return min(pin, key=lambda ln: abs(1 / pin[ln][0] - 1 / pin[ln][1])) if pin else None


def _best(books: dict, line: float, i: int) -> dict | None:
    best = None
    for key, name in SOFT_BOOKS.items():
        o = (books.get(key, {}).get(line) or (None, None))[i]
        if o and (best is None or o > best["odd"]):
            best = {"book": name, "odd": round(o, 3)}
    return best


# ------------------------------------------------------------------ mercados de um jogo
def match_goals(books: dict, lam: tuple[float, float] | None) -> tuple[dict, list[dict]]:
    """(resumo de golos do jogo, lista de seleções)."""
    pin = books.get(config.SHARP_BOOK, {})
    line = main_line(pin)
    if line is None and lam is None:
        return {"source": None}, []
    total = mk.anchor(line, devig(pin[line])[0]) if line is not None else sum(lam)
    pmf, pmf_model = mk.goals_pmf(total), (mk.goals_pmf(sum(lam)) if lam else None)
    info: dict = {"source": "pinnacle" if line is not None else "modelo", "total": _r(total, 2), "line": line,
                  "dist": [_r(x) for x in pmf[:6]] + [_r(pmf[6:].sum())]}
    xg = None
    if lam:
        k = total / sum(lam)
        xg = (lam[0] * k, lam[1] * k)
        m = mk.score_matrix(*xg)
        info.update(xg=[_r(x, 2) for x in xg], xg_model=[_r(x, 2) for x in lam],
                    res=[_r(np.tril(m, -1).sum()), _r(np.trace(m)), _r(np.triu(m, 1).sum())])

    out: list[dict] = []

    def add(key, market, group, label, ln, side, o: mk.Outcome, p_model, edge, best=None, alert=False):
        fair = mk.fair_odds(o)
        e = {"key": key, "market": market, "group": group, "label": label, "line": ln, "side": side,
             "p": _r(o[0] + o[1]), "p_model": _r(p_model), "fair": _r(fair, 3), "min_odd": None, "exact": False,
             "best": best, "edge": None, "value": False, "kelly_min": 0.0}
        if edge is not None and math.isfinite(fair):
            e["min_odd"], e["exact"] = _ceil(fair * (1 + edge)), edge == config.EDGE_LINE
            if best:
                e["edge"] = _r(best["odd"] / fair - 1)
                e["value"] = bool(alert and best["odd"] >= e["min_odd"]
                                  and config.VALUE_ODDS_MIN <= best["odd"] <= config.VALUE_ODDS_MAX)
            if e["value"]:
                e["kelly_min"] = kelly(1 / fair, e["min_odd"])
        out.append(e)

    lines = sorted(set(config.GOAL_LINES) | ({line} if line is not None else set()))
    for ln in lines:
        near = line is not None and abs(ln - line) <= config.NEAR_LINE
        edge = None if line is None else config.EDGE_LINE if ln == line else config.EDGE_NEAR if near else config.EDGE_FAR
        for i, (side, word) in enumerate((("over", "Mais"), ("under", "Menos"))):
            pm = mk.total_outcome(pmf_model, ln, side) if pmf_model is not None else None
            add(f"ou|{ln}|{side}", "ou", "Total de golos", f"{word} de {fmt(ln)} golos", ln, side,
                mk.total_outcome(pmf, ln, side), pm[0] + pm[1] if pm else None, edge, _best(books, ln, i), near)
    if xg:
        def yes(a):
            return (1 - math.exp(-a[0])) * (1 - math.exp(-a[1]))
        edge = config.EDGE_FAR if line is not None else None
        for side, lab in (("sim", "Ambas marcam: sim"), ("nao", "Ambas marcam: não")):
            p, pm = (yes(xg), yes(lam)) if side == "sim" else (1 - yes(xg), 1 - yes(lam))
            add(f"btts|{side}", "btts", "Ambas marcam", lab, None, side, mk.binary(p), pm, edge)
    return info, out


# ------------------------------------------------------------------ todos os jogos
def build_matches(events: dict[str, list[dict]], snapshots: dict[str, dict], tm: TeamMap,
                  ratings: dict[str, Ratings], cup: CupModel | None, now) -> list[dict]:
    matches = []
    for sport_key, evs in events.items():
        comp = config.COMP_BY_ODDS[sport_key]
        for e in evs:
            if parse_time(e["commence_time"]) < now:
                continue
            snap = snapshots.get(e["id"])
            fd_h = fd_a = None
            if comp.tier > 0:
                fd_h, fd_a = tm.domestic(e["home_team"], comp.country), tm.domestic(e["away_team"], comp.country)
            lam = model_goals(comp.key, fd_h, fd_a, ratings, cup, e["home_team"], e["away_team"])
            goals, entries = match_goals(parse_totals(snap) if snap else {}, lam)
            matches.append({
                "id": e["id"], "comp": comp.key, "kickoff": e["commence_time"],
                "home": e["home_team"], "away": e["away_team"], "fd_home": fd_h, "fd_away": fd_a,
                "odds_at": snap.get("fetched_at") if snap else None, "goals": goals, "entries": entries,
            })
    matches.sort(key=lambda x: (x["kickoff"], x["comp"]))
    return matches


def build_alerts(matches: list[dict]) -> list[dict]:
    """Um alerta por lado (mais/menos) e jogo: o de maior vantagem. Linhas vizinhas são a mesma aposta."""
    out = []
    for m in matches:
        best: dict[str, dict] = {}
        for e in m["entries"]:
            if e["value"] and (e["side"] not in best or e["edge"] > best[e["side"]]["edge"]):
                best[e["side"]] = e
        base = {k: m[k] for k in ("id", "comp", "kickoff", "home", "away", "odds_at")}
        out += [{**base, **e} for e in best.values()]
    return sorted(out, key=lambda x: (x["kickoff"], -x["edge"]))
