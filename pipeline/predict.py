"""Previsões dos próximos jogos: probabilidades do modelo, preço justo da Pinnacle, odd mínima e valor.

Lógica de "Valor" (validada no backtest): a odd de uma casa recreativa é >= preço justo da Pinnacle
(sem margem) × (1 + vantagem mínima). O utilizador aposta nas casas portuguesas (Betano, Betclic,
Bwin, 888sport) se a odd lá for >= "odd mínima".
"""
from __future__ import annotations

import itertools
import logging
import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config
from .models import markets as mk
from .models.combiner import blend_matrix
from .models.cups import CupModel
from .models.ratings import Ratings
from .names import TeamMap
from .sources.oddsapi import parse_bookmakers, parse_time

log = logging.getLogger(__name__)

# casas recreativas ("soft") usadas como indicador de que as casas portuguesas também estão acima do preço justo
SOFT_BOOKS = {
    "betclic_fr": "Betclic (FR)", "sport888": "888sport", "williamhill": "William Hill", "unibet_fr": "Unibet",
    "unibet_nl": "Unibet", "unibet_se": "Unibet", "winamax_fr": "Winamax", "winamax_de": "Winamax",
    "pmu_fr": "PMU", "leovegas_se": "LeoVegas", "betsson": "Betsson", "nordicbet": "NordicBet",
    "tipico_de": "Tipico", "codere_it": "Codere", "coolbet": "Coolbet",
}


@dataclass
class DomesticModel:
    goals: dict[str, Ratings]       # por país
    corners: dict[str, Ratings]
    ht_ratio: dict[str, tuple[float, float]]
    lgbm_1x2: dict[str, np.ndarray]  # match_id -> [p1,pX,p2] combinado (LightGBM + Poisson)


# ------------------------------------------------------------------ utilitários
def devig(odds: list[float]) -> list[float]:
    inv = [1.0 / o for o in odds]
    s = sum(inv)
    return [x / s for x in inv]


def kelly(p: float, odd: float) -> float:
    if odd <= 1:
        return 0.0
    ev = p * odd - 1
    if ev <= 0:
        return 0.0
    return round(min(config.KELLY_CAP, config.KELLY_FRACTION * ev / (odd - 1)), 4)


def fmt_line(x: float) -> str:
    s = f"{x:+.2f}".rstrip("0").rstrip(".")
    return s if s not in ("+0", "-0") else "0"


def _r(x, n=4):
    return None if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))) else round(float(x), n)


# ------------------------------------------------------------------ mercados de um jogo
def model_matrices(comp: str, fd_home: str | None, fd_away: str | None, dom: DomesticModel,
                   cup: CupModel | None, oa_home: str, oa_away: str, match_id: str | None):
    """Devolve (matriz golos, matriz 1.ª parte, matriz cantos, info) ou Nones."""
    c = config.COMP_BY_KEY[comp]
    info: dict = {}
    if c.tier > 0:
        r = dom.goals.get(c.country)
        if r is None or fd_home is None or fd_away is None or not (r.knows(fd_home) and r.knows(fd_away)):
            return None, None, None, info
        lh, la = r.lambdas(comp, fd_home, fd_away)
        m = mk.score_matrix(lh, la, r.rho)
        if match_id in dom.lgbm_1x2:
            m = blend_matrix(m, dom.lgbm_1x2[match_id])
        rh, ra = dom.ht_ratio.get(comp, (0.44, 0.45))
        cm = None
        rc = dom.corners.get(c.country)
        if rc is not None and rc.knows(fd_home) and rc.knows(fd_away):
            ch, ca = rc.lambdas(comp, fd_home, fd_away)
            cm = mk.count_matrix(ch, ca, rc.dispersion.get(comp, 1.3))
            info["corners"] = [_r(ch, 2), _r(ca, 2)]
        info.update(xg=[_r(lh, 2), _r(la, 2)], source="liga",
                    strength={"home": {"att": _r(r.attack[fd_home], 3), "def": _r(r.defence[fd_home], 3)},
                              "away": {"att": _r(r.attack[fd_away], 3), "def": _r(r.defence[fd_away], 3)}})
        return m, mk.score_matrix(lh * rh, la * ra), cm, info
    if cup is None:
        return None, None, None, info
    pred = cup.predict(comp, oa_home, oa_away)
    if pred is None:
        return None, None, None, info
    lh, la = pred["lam_h"], pred["lam_a"]
    info.update(xg=[_r(lh, 2), _r(la, 2)], source="taça", elo=[_r(pred["elo_h"], 0), _r(pred["elo_a"], 0)],
                elo_source=pred["source"])
    return mk.score_matrix(lh, la, -0.05), mk.score_matrix(lh * 0.44, la * 0.45), None, info


def _soft_prices(books: dict, getter) -> tuple[dict | None, dict | None]:
    """(melhor odd nas casas de referência PT, melhor odd entre todas as casas recreativas)."""
    ref = best = None
    for key, name in SOFT_BOOKS.items():
        b = books.get(key)
        if not b:
            continue
        o = getter(b)
        if o is None or o <= 1:
            continue
        if key in config.PROXY_BOOKS and (ref is None or o > ref["odd"]):
            ref = {"book": config.PROXY_BOOKS[key], "odd": round(o, 3)}
        if best is None or o > best["odd"]:
            best = {"book": name, "odd": round(o, 3)}
    return ref, best


def _sharp_entry(key, market, group, label, p_mkt, p_model, books, getter, line=None, side=None):
    edge_min = config.MIN_EDGE[market]
    fair = 1.0 / p_mkt
    min_odd = fair * (1 + edge_min)
    ref, best = _soft_prices(books, getter)
    best_odd = best["odd"] if best else None
    value = bool(best_odd and best_odd >= min_odd and config.VALUE_ODDS_MIN <= best_odd <= config.VALUE_ODDS_MAX)
    return {
        "key": key, "market": market, "group": group, "label": label, "line": line, "side": side,
        "source": "pinnacle", "p": _r(p_mkt), "p_model": _r(p_model), "fair": _r(fair, 3), "min_odd": _r(min_odd, 3),
        "ref": ref, "best": best, "edge": _r(best_odd / fair - 1) if best_odd else None,
        "value": value, "value_ref": bool(ref and ref["odd"] >= min_odd),
        "kelly_min": kelly(p_mkt, min_odd), "kelly_best": kelly(p_mkt, best_odd) if best_odd else 0.0,
    }


def _model_entry(key, market, group, label, outcome, line=None, side=None):
    fair = mk.fair_odds(outcome)
    return {"key": key, "market": market, "group": group, "label": label, "line": line, "side": side,
            "source": "modelo", "p_model": _r(mk.win_prob(outcome)), "fair": _r(fair, 3) if fair < 1000 else None}


def match_entries(home: str, away: str, books: dict, m, mht, mc) -> list[dict]:
    out: list[dict] = []
    pin = books.get(config.SHARP_BOOK, {})
    allm = mk.all_markets(m, mht, mc) if m is not None else {}

    def pm(mkey, sel):
        o = allm.get(mkey, {}).get(sel)
        return mk.win_prob(o) if o else None

    labels_1x2 = {"1": f"Vitória {home}", "X": "Empate", "2": f"Vitória {away}"}
    # ---- 1X2 e dupla hipótese (preço da Pinnacle)
    if "h2h" in pin:
        p = dict(zip(("1", "X", "2"), devig([pin["h2h"]["1"], pin["h2h"]["X"], pin["h2h"]["2"]])))
        for s in ("1", "X", "2"):
            out.append(_sharp_entry(f"1x2|{s}", "1x2", "Resultado", labels_1x2[s], p[s], pm("1x2", s), books,
                                    lambda b, s=s: b.get("h2h", {}).get(s), side=s))
        dc_lab = {"1X": f"{home} ou empate (1X)", "X2": f"{away} ou empate (X2)", "12": "Não há empate (12)"}
        for s, (a, b2) in {"1X": ("1", "X"), "X2": ("X", "2"), "12": ("1", "2")}.items():
            def dutch(bk, a=a, b2=b2):
                h = bk.get("h2h")
                return 1.0 / (1.0 / h[a] + 1.0 / h[b2]) if h else None
            out.append(_sharp_entry(f"dc|{s}", "dc", "Dupla hipótese", dc_lab[s], p[a] + p[b2], pm("dc", s), books, dutch, side=s))
    elif m is not None:
        for s in ("1", "X", "2"):
            out.append(_model_entry(f"1x2|{s}", "1x2", "Resultado", labels_1x2[s], allm["1x2"][s], side=s))
    # ---- totais (linha principal da Pinnacle)
    for line, (o_over, o_under) in sorted(pin.get("totals", {}).items()):
        p_over, p_under = devig([o_over, o_under])
        mo = allm.get(f"ou:{line}") or ({"over": mk.total_outcome(m, line, "over"), "under": mk.total_outcome(m, line, "under")} if m is not None else {})
        for side, p, lab in (("over", p_over, f"Mais de {line:g} golos"), ("under", p_under, f"Menos de {line:g} golos")):
            out.append(_sharp_entry(f"ou|{line}|{side}", "ou", "Golos", lab, p, mk.win_prob(mo[side]) if mo else None, books,
                                    lambda b, line=line, side=side: (b.get("totals", {}).get(line) or (None, None))[0 if side == "over" else 1],
                                    line=line, side=side))
    # ---- handicap asiático (linha principal da Pinnacle)
    for line, (o_h, o_a) in sorted(pin.get("spreads", {}).items()):
        p_h, p_a = devig([o_h, o_a])
        mh = mk.handicap_outcome(m, line, "home") if m is not None else None
        ma = mk.handicap_outcome(m, -line, "away") if m is not None else None
        for side, p, lab, mo, ln in (("home", p_h, f"{home} {fmt_line(line)}", mh, line), ("away", p_a, f"{away} {fmt_line(-line)}", ma, -line)):
            pmod = 1.0 / mk.fair_odds(mo) if mo else None
            out.append(_sharp_entry(f"ah|{line}|{side}", "ah", "Handicap asiático", lab, p, pmod, books,
                                    lambda b, line=line, side=side: (b.get("spreads", {}).get(line) or (None, None))[0 if side == "home" else 1],
                                    line=ln, side=side))
    if m is None:
        return out
    # ---- só modelo (sem odds validadas)
    have = {e["key"] for e in out}
    for line in (1.5, 2.5, 3.5):
        for side, lab in (("over", f"Mais de {line:g} golos"), ("under", f"Menos de {line:g} golos")):
            k = f"ou|{line}|{side}"
            if k not in have:
                out.append(_model_entry(k, "ou", "Golos", lab, allm[f"ou:{line}"][side], line, side))
    out.append(_model_entry("btts|sim", "btts", "Ambas marcam", "Ambas marcam: Sim", allm["btts"]["sim"], side="sim"))
    out.append(_model_entry("btts|nao", "btts", "Ambas marcam", "Ambas marcam: Não", allm["btts"]["nao"], side="nao"))
    for s, lab in (("1", f"Intervalo: {home}"), ("X", "Intervalo: empate"), ("2", f"Intervalo: {away}")):
        out.append(_model_entry(f"ht1x2|{s}", "ht1x2", "1.ª parte", lab, allm["ht1x2"][s], side=s))
    for line in (0.5, 1.5):
        for side, lab in (("over", f"1.ª parte: mais de {line:g}"), ("under", f"1.ª parte: menos de {line:g}")):
            out.append(_model_entry(f"htou|{line}|{side}", "htou", "1.ª parte", lab, allm[f"htou:{line}"][side], line, side))
    if mc is not None:
        for line in (8.5, 9.5, 10.5, 11.5):
            for side, lab in (("over", f"Cantos: mais de {line:g}"), ("under", f"Cantos: menos de {line:g}")):
                out.append(_model_entry(f"corners_ou|{line}|{side}", "corners_ou", "Cantos", lab, allm[f"corners_ou:{line}"][side], line, side))
    return out


# ------------------------------------------------------------------ todos os jogos
def build_matches(events: dict[str, list[dict]], snapshots: dict[str, dict], tm: TeamMap,
                  dom: DomesticModel, cup: CupModel | None, now) -> list[dict]:
    matches = []
    for sport_key, evs in events.items():
        comp = config.COMP_BY_ODDS[sport_key]
        for e in evs:
            kickoff = parse_time(e["commence_time"])
            if kickoff < now:
                continue
            snap = snapshots.get(e["id"])
            books = parse_bookmakers(snap) if snap else {}
            fd_h = fd_a = None
            if comp.tier > 0:
                fd_h, fd_a = tm.domestic(e["home_team"], comp.country), tm.domestic(e["away_team"], comp.country)
            mid = f"{comp.key}|{kickoff.strftime('%Y-%m-%d')}|{fd_h}|{fd_a}"
            m, mht, mc, info = model_matrices(comp.key, fd_h, fd_a, dom, cup, e["home_team"], e["away_team"], mid)
            entries = match_entries(e["home_team"], e["away_team"], books, m, mht, mc)
            matches.append({
                "id": e["id"], "comp": comp.key, "kickoff": e["commence_time"],
                "home": e["home_team"], "away": e["away_team"], "fd_home": fd_h, "fd_away": fd_a,
                "odds_at": snap.get("fetched_at") if snap else None,
                "has_pinnacle": bool(books.get(config.SHARP_BOOK, {}).get("h2h")),
                "model": info, "entries": entries,
            })
    matches.sort(key=lambda x: (x["kickoff"], x["comp"]))
    return matches


def build_picks(matches: list[dict]) -> dict:
    value, safe = [], []
    for mt in matches:
        base = {k: mt[k] for k in ("id", "comp", "kickoff", "home", "away", "odds_at")}
        best_safe = None
        for e in mt["entries"]:
            if e["source"] != "pinnacle":
                continue
            if e["value"]:
                value.append({**base, **e})
            if e["p"] >= config.SAFE_MIN_PROB and e["fair"] >= 1.15 and (best_safe is None or e["p"] > best_safe["p"]):
                best_safe = e
        if best_safe:
            safe.append({**base, **best_safe})
    value.sort(key=lambda x: -x["edge"])
    safe.sort(key=lambda x: -x["p"])
    return {"value": value, "safe": safe[:40], "combos": build_combos(value)}


def build_combos(value: list[dict]) -> list[dict]:
    """Combinadas de 2–4 seleções de jogos diferentes, todas com valor (vantagem multiplica-se)."""
    legs, seen = [], set()
    for v in value:  # já ordenado por vantagem
        if v["id"] in seen or v["best"] is None or v["best"]["odd"] > 4.0:
            continue
        seen.add(v["id"])
        legs.append(v)
        if len(legs) == 8:
            break
    combos = []
    for n in (2, 3, 4):
        if len(legs) < n:
            break
        best = None
        for combo in itertools.combinations(legs, n):
            p = float(np.prod([c["p"] for c in combo]))
            fair = float(np.prod([c["fair"] for c in combo]))
            odd = float(np.prod([c["best"]["odd"] for c in combo]))
            ev = p * odd - 1
            if best is None or ev > best["ev"]:
                best = {"legs": [{k: c[k] for k in ("id", "comp", "kickoff", "home", "away", "label", "fair", "min_odd", "best", "p")} for c in combo],
                        "p": round(p, 4), "fair": round(fair, 2), "min_odd": round(float(np.prod([c["min_odd"] for c in combo])), 2),
                        "best_odd": round(odd, 2), "ev": round(ev, 4), "kelly": kelly(p, odd)}
        combos.append(best)
    return combos
