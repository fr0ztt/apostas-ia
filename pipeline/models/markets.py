"""Mercados de golos a partir de um modelo de Poisson, e liquidação de apostas.

Os golos de cada equipa seguem uma distribuição de Poisson independente. Quando a Pinnacle tem preço para uma
linha de golos, o total esperado é ajustado para que o Poisson dê exatamente o preço justo dela (`anchor`).
Assim obtemos o preço justo das outras linhas (1.5, 2.5, 3.5) e de "ambas marcam".

Cada seleção é descrita pelas probabilidades dos resultados possíveis da aposta:
(ganha, meia-ganha, devolvida, meia-perdida, perde). Linhas asiáticas (.25/.75) usam as meias.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.optimize import brentq
from scipy.stats import poisson

from .. import config

Outcome = tuple[float, float, float, float, float]  # win, half_win, push, half_loss, loss
MAX_TOTAL = 25


# ------------------------------------------------------------------ distribuições
def score_matrix(lh: float, la: float, n: int = config.MAX_GOALS) -> np.ndarray:
    g = np.arange(n + 1)
    m = np.outer(poisson.pmf(g, lh), poisson.pmf(g, la))
    return m / m.sum()


def goals_pmf(total: float) -> np.ndarray:
    """P(0), P(1), ... golos no jogo. A soma de dois Poisson é um Poisson."""
    p = poisson.pmf(np.arange(MAX_TOTAL + 1), total)
    return p / p.sum()


# ------------------------------------------------------------------ resultados de apostas
def _line_parts(line: float) -> list[float]:
    """Linha asiática .25/.75 divide-se em duas metades."""
    frac = round((line * 4) % 4) / 4  # 0, .25, .5, .75
    if frac in (0.25, 0.75):
        return [line - 0.25, line + 0.25]
    return [line]


def _outcome(p: np.ndarray, margin: np.ndarray, line: float) -> Outcome:
    """p: probabilidade de cada caso; margin + line > 0 ganha, == 0 devolvida, < 0 perde."""
    s = sum(np.sign(np.round(margin + x, 6)) for x in _line_parts(line)) * (2 / len(_line_parts(line)))
    return tuple(float(p[s == v].sum()) for v in (2, 1, 0, -1, -2))


def total_outcome(pmf: np.ndarray, line: float, side: str) -> Outcome:
    """Mais/menos `line` golos, dada a distribuição do total."""
    g = np.arange(len(pmf), dtype=float)
    return _outcome(pmf, g, -line) if side == "over" else _outcome(pmf, -g, line)


def binary(p: float) -> Outcome:
    return (p, 0.0, 0.0, 0.0, 1.0 - p)


def fair_odds(o: Outcome) -> float:
    w, hw, _, hl, l = o
    num = w + hw / 2
    return math.inf if num <= 1e-9 else 1 + (l + hl / 2) / num


def anchor(line: float, p_over: float) -> float:
    """Total de golos esperado que reproduz o preço justo da Pinnacle (p_over = 1 / odd justa de 'mais')."""
    def f(t):
        return 1 / fair_odds(total_outcome(goals_pmf(t), line, "over")) - p_over
    lo, hi = 0.2, 9.0
    if f(lo) > 0:
        return lo
    if f(hi) < 0:
        return hi
    return float(brentq(f, lo, hi, xtol=1e-5))


# ------------------------------------------------------------------ liquidação
def settle(market: str, side: str, line: float | None, hg: int, ag: int) -> float:
    """1 (ganha), 0.5, 0, -0.5 ou -1. Os mercados 1x2, dc e ah só servem para fechar apostas antigas."""
    if market in ("1x2", "dc"):
        r = "1" if hg > ag else "X" if hg == ag else "2"
        return 1.0 if r in side else -1.0
    if market == "btts":
        return 1.0 if (side == "sim") == (hg > 0 and ag > 0) else -1.0
    if market == "ou":
        margin, ln = (hg + ag, -line) if side == "over" else (-(hg + ag), line)
    elif market == "ah":
        margin, ln = (hg - ag if side == "home" else ag - hg), line
    else:
        raise ValueError(f"mercado desconhecido: {market}")
    o = _outcome(np.ones(1), np.array([float(margin)]), ln)
    return o[0] + 0.5 * o[1] - 0.5 * o[3] - o[4]


def profit(odds: float, result: float) -> float:
    """Lucro por unidade dado o resultado de settle()."""
    return result * (odds - 1) if result > 0 else result
