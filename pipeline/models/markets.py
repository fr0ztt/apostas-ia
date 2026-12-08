"""Probabilidades de cada mercado a partir das distribuições de golos/cantos, e liquidação de apostas.

Cada seleção é descrita pelas probabilidades dos resultados possíveis da aposta:
(ganha, meia-ganha, devolvida, meia-perdida, perde). Linhas asiáticas (.25/.75) usam as meias.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.stats import nbinom, poisson

from .. import config

Outcome = tuple[float, float, float, float, float]  # win, half_win, push, half_loss, loss


# ------------------------------------------------------------------ distribuições
def score_matrix(lh: float, la: float, rho: float = 0.0, n: int = config.MAX_GOALS) -> np.ndarray:
    g = np.arange(n + 1)
    m = np.outer(poisson.pmf(g, lh), poisson.pmf(g, la))
    if rho:
        m[0, 0] *= 1 - lh * la * rho
        m[0, 1] *= 1 + lh * rho
        m[1, 0] *= 1 + la * rho
        m[1, 1] *= 1 - rho
    m = np.clip(m, 0, None)
    return m / m.sum()


def nb_pmf(mean: float, disp: float, n: int) -> np.ndarray:
    """Binomial negativa com variância = disp * média (disp=1 → Poisson)."""
    k = np.arange(n + 1)
    if disp <= 1.0001:
        p = poisson.pmf(k, mean)
    else:
        r = mean / (disp - 1)
        p = nbinom.pmf(k, r, r / (r + mean))
    return p / p.sum()


def count_matrix(mh: float, ma: float, disp: float, n: int = 25) -> np.ndarray:
    return np.outer(nb_pmf(mh, disp, n), nb_pmf(ma, disp, n))


# ------------------------------------------------------------------ resultados de apostas
def _line_parts(line: float) -> list[float]:
    """Linha asiática .25/.75 divide-se em duas metades."""
    frac = round((line * 4) % 4) / 4  # 0, .25, .5, .75
    if frac in (0.25, 0.75):
        return [line - 0.25, line + 0.25]
    return [line]


def _settle_single(margin: np.ndarray, line: float) -> np.ndarray:
    """margin + line > 0 ganha, == 0 devolvida, < 0 perde. Devolve 1, 0, -1."""
    v = margin + line
    return np.sign(np.round(v, 6))


def handicap_outcome(m: np.ndarray, line: float, side: str) -> Outcome:
    """Handicap asiático. side='home' aposta na casa com `line` (ex.: -0.75)."""
    n1, n2 = m.shape
    diff = np.subtract.outer(np.arange(n1), np.arange(n2)).astype(float)
    margin = diff if side == "home" else -diff
    return _outcome_from_margin(m, margin, line)


def total_outcome(m: np.ndarray, line: float, side: str) -> Outcome:
    """Mais/menos `line` sobre a soma (golos ou cantos)."""
    n1, n2 = m.shape
    tot = np.add.outer(np.arange(n1), np.arange(n2)).astype(float)
    margin = (tot if side == "over" else -tot)
    return _outcome_from_margin(m, margin, -line if side == "over" else line)


def team_total_outcome(m: np.ndarray, line: float, side: str, team: str) -> Outcome:
    n1, n2 = m.shape
    goals = np.repeat(np.arange(n1)[:, None], n2, 1) if team == "home" else np.repeat(np.arange(n2)[None, :], n1, 0)
    margin = goals.astype(float) if side == "over" else -goals.astype(float)
    return _outcome_from_margin(m, margin, -line if side == "over" else line)


def _outcome_from_margin(m: np.ndarray, margin: np.ndarray, line: float) -> Outcome:
    parts = _line_parts(line)
    if len(parts) == 1:
        s = _settle_single(margin, parts[0])
        return (float(m[s > 0].sum()), 0.0, float(m[s == 0].sum()), 0.0, float(m[s < 0].sum()))
    s = _settle_single(margin, parts[0]) + _settle_single(margin, parts[1])  # -2..2
    return (float(m[s == 2].sum()), float(m[s == 1].sum()), float(m[s == 0].sum()),
            float(m[s == -1].sum()), float(m[s == -2].sum()))


def binary(p: float) -> Outcome:
    return (p, 0.0, 0.0, 0.0, 1.0 - p)


# ------------------------------------------------------------------ valor
def expected_value(odds: float, o: Outcome) -> float:
    w, hw, _, hl, l = o
    return w * (odds - 1) + hw * (odds - 1) / 2 - hl / 2 - l


def fair_odds(o: Outcome) -> float:
    w, hw, _, hl, l = o
    num = w + hw / 2
    if num <= 1e-9:
        return math.inf
    return 1 + (l + hl / 2) / num


def win_prob(o: Outcome) -> float:
    """Probabilidade de não perder dinheiro (ganhar ou meia-ganhar), sem contar devoluções."""
    return o[0] + o[1]


def kelly_stake(odds: float, o: Outcome, fraction: float = config.KELLY_FRACTION, cap: float = config.KELLY_CAP) -> float:
    ev = expected_value(odds, o)
    if ev <= 0 or odds <= 1:
        return 0.0
    return float(min(cap, fraction * ev / (odds - 1)))


def settle(o_market: str, selection: str, line: float | None, hg: int, ag: int,
           hthg: int | None = None, htag: int | None = None,
           hc: int | None = None, ac: int | None = None) -> float | None:
    """Lucro por unidade apostada, como fração de (odds-1) para ganhos: devolve 1 (ganha), 0.5, 0, -0.5, -1.
    None se faltam dados para liquidar."""
    m = np.zeros((max(hg, 0) + 1, max(ag, 0) + 1))
    m[hg, ag] = 1.0

    def res(o: Outcome) -> float:
        w, hw, p, hl, l = o
        return 1.0 * w + 0.5 * hw - 0.5 * hl - 1.0 * l

    if o_market == "1x2":
        r = "1" if hg > ag else "X" if hg == ag else "2"
        return 1.0 if selection == r else -1.0
    if o_market == "dc":
        r = "1" if hg > ag else "X" if hg == ag else "2"
        return 1.0 if r in selection else -1.0
    if o_market == "btts":
        yes = hg > 0 and ag > 0
        return 1.0 if (selection == "sim") == yes else -1.0
    if o_market == "ou":
        return res(total_outcome(m, line, selection))
    if o_market == "ah":
        return res(handicap_outcome(m, line, selection))
    if o_market == "eh":   # handicap europeu 3 vias: line aplicada à casa
        d = hg + line - ag
        r = "1" if d > 0 else "X" if d == 0 else "2"
        return 1.0 if selection == r else -1.0
    if o_market == "tt_home":
        return res(team_total_outcome(m, line, selection, "home"))
    if o_market == "tt_away":
        return res(team_total_outcome(m, line, selection, "away"))
    if o_market in ("ht1x2", "htou"):
        if hthg is None or htag is None or np.isnan(hthg) or np.isnan(htag):
            return None
        hthg, htag = int(hthg), int(htag)
        if o_market == "ht1x2":
            r = "1" if hthg > htag else "X" if hthg == htag else "2"
            return 1.0 if selection == r else -1.0
        mh = np.zeros((hthg + 1, htag + 1)); mh[hthg, htag] = 1
        return res(total_outcome(mh, line, selection))
    if o_market in ("corners_ou", "corners_1x2"):
        if hc is None or ac is None or np.isnan(hc) or np.isnan(ac):
            return None
        hc, ac = int(hc), int(ac)
        if o_market == "corners_1x2":
            r = "1" if hc > ac else "X" if hc == ac else "2"
            return 1.0 if selection == r else -1.0
        mc = np.zeros((hc + 1, ac + 1)); mc[hc, ac] = 1
        return res(total_outcome(mc, line, selection))
    raise ValueError(f"mercado desconhecido: {o_market}")


def profit(odds: float, result: float) -> float:
    """Lucro por unidade dado o resultado de settle()."""
    if result > 0:
        return result * (odds - 1)
    return result


# ------------------------------------------------------------------ todos os mercados de um jogo
GOAL_LINES = [0.5, 1.5, 2.5, 3.5, 4.5]
HT_LINES = [0.5, 1.5, 2.5]
CORNER_LINES = [7.5, 8.5, 9.5, 10.5, 11.5, 12.5]
AH_LINES = [x / 4 for x in range(-12, 13)]  # -3.0 .. +3.0


def all_markets(goals: np.ndarray, ht: np.ndarray | None, corners: np.ndarray | None) -> dict[str, dict[str, Outcome]]:
    """Devolve {mercado: {seleção: Outcome}}. Chaves com linha: 'ou:2.5', 'ah:-0.75', etc."""
    out: dict[str, dict[str, Outcome]] = {}
    ph, pd_, pa = float(np.tril(goals, -1).sum()), float(np.trace(goals)), float(np.triu(goals, 1).sum())
    out["1x2"] = {"1": binary(ph), "X": binary(pd_), "2": binary(pa)}
    out["dc"] = {"1X": binary(ph + pd_), "X2": binary(pd_ + pa), "12": binary(ph + pa)}
    p_btts = float(goals[1:, 1:].sum())
    out["btts"] = {"sim": binary(p_btts), "nao": binary(1 - p_btts)}
    for ln in GOAL_LINES:
        out[f"ou:{ln}"] = {"over": total_outcome(goals, ln, "over"), "under": total_outcome(goals, ln, "under")}
    for ln in (0.5, 1.5, 2.5):
        out[f"tt_home:{ln}"] = {"over": team_total_outcome(goals, ln, "over", "home"),
                                "under": team_total_outcome(goals, ln, "under", "home")}
        out[f"tt_away:{ln}"] = {"over": team_total_outcome(goals, ln, "over", "away"),
                                "under": team_total_outcome(goals, ln, "under", "away")}
    for ln in AH_LINES:
        out[f"ah:{ln}"] = {"home": handicap_outcome(goals, ln, "home"), "away": handicap_outcome(goals, -ln, "away")}
    for ln in (-2, -1, 1, 2):  # handicap europeu (3 vias) aplicado à casa
        n1, n2 = goals.shape
        d = np.subtract.outer(np.arange(n1), np.arange(n2)) + ln
        out[f"eh:{ln}"] = {"1": binary(float(goals[d > 0].sum())), "X": binary(float(goals[d == 0].sum())),
                           "2": binary(float(goals[d < 0].sum()))}
    if ht is not None:
        out["ht1x2"] = {"1": binary(float(np.tril(ht, -1).sum())), "X": binary(float(np.trace(ht))),
                        "2": binary(float(np.triu(ht, 1).sum()))}
        for ln in HT_LINES:
            out[f"htou:{ln}"] = {"over": total_outcome(ht, ln, "over"), "under": total_outcome(ht, ln, "under")}
    if corners is not None:
        out["corners_1x2"] = {"1": binary(float(np.tril(corners, -1).sum())), "X": binary(float(np.trace(corners))),
                              "2": binary(float(np.triu(corners, 1).sum()))}
        for ln in CORNER_LINES:
            out[f"corners_ou:{ln}"] = {"over": total_outcome(corners, ln, "over"),
                                       "under": total_outcome(corners, ln, "under")}
    return out
