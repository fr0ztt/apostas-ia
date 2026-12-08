"""Contexto estatístico de cada jogo, legível por pessoas e pelo analista IA.

Só usa os resultados das ligas (football-data): classificação, forma, médias recentes (golos, remates,
cantos, cartões), desempenho em casa/fora, confrontos diretos e descanso. Nas taças europeias usa os
dados da liga de cada equipa, quando a equipa é conhecida.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config


def _team_rows(df: pd.DataFrame, team: str) -> pd.DataFrame:
    """Jogos de uma equipa vistos do lado dela (gf/ga/remates/cantos a favor e contra)."""
    h = df[df["home"] == team]
    a = df[df["away"] == team]
    cols = {"date": "date", "comp": "comp", "season": "season"}
    home = pd.DataFrame({**{k: h[v] for k, v in cols.items()}, "venue": "C", "opp": h["away"],
                         "gf": h["fthg"], "ga": h["ftag"], "sf": h["hs"], "sa": h["as_"], "sotf": h["hst"], "sota": h["ast"],
                         "cf": h["hc"], "ca": h["ac"], "yc": h["hy"]})
    away = pd.DataFrame({**{k: a[v] for k, v in cols.items()}, "venue": "F", "opp": a["home"],
                         "gf": a["ftag"], "ga": a["fthg"], "sf": a["as_"], "sa": a["hs"], "sotf": a["ast"], "sota": a["hst"],
                         "cf": a["ac"], "ca": a["hc"], "yc": a["ay"]})
    t = pd.concat([home, away]).sort_values("date")
    t["res"] = np.select([t["gf"] > t["ga"], t["gf"] == t["ga"]], ["V", "E"], "D")
    return t


def _avg(t: pd.DataFrame, col: str) -> float | None:
    v = t[col].dropna()
    return round(float(v.mean()), 2) if len(v) else None


def league_table(df: pd.DataFrame, comp: str, season: int) -> list[dict]:
    d = df[(df["comp"] == comp) & (df["season"] == season)].dropna(subset=["fthg", "ftag"])
    rows: dict[str, dict] = {}
    for r in d.itertuples():
        for team, gf, ga in ((r.home, r.fthg, r.ftag), (r.away, r.ftag, r.fthg)):
            x = rows.setdefault(team, {"team": team, "j": 0, "v": 0, "e": 0, "d": 0, "gm": 0, "gs": 0, "pts": 0})
            x["j"] += 1
            x["gm"] += int(gf)
            x["gs"] += int(ga)
            if gf > ga:
                x["v"] += 1
                x["pts"] += 3
            elif gf == ga:
                x["e"] += 1
                x["pts"] += 1
            else:
                x["d"] += 1
    table = sorted(rows.values(), key=lambda x: (-x["pts"], -(x["gm"] - x["gs"]), -x["gm"]))
    for i, x in enumerate(table, 1):
        x["pos"] = i
    return table


def team_context(df: pd.DataFrame, team: str, venue: str, before: pd.Timestamp, table: list[dict] | None) -> dict | None:
    t = _team_rows(df[df["date"] < before].dropna(subset=["fthg", "ftag"]), team)
    if t.empty:
        return None
    last5, last10 = t.tail(5), t.tail(10)
    at_venue = t[t["venue"] == venue].tail(8)
    row = next((x for x in table or [] if x["team"] == team), None)
    return {
        "team": team,
        "table": ({k: row[k] for k in ("pos", "j", "v", "e", "d", "gm", "gs", "pts")} | {"of": len(table)}) if row else None,
        "form": [{"date": r.date.strftime("%Y-%m-%d"), "venue": r.venue, "opp": r.opp, "score": f"{int(r.gf)}-{int(r.ga)}", "res": r.res}
                 for r in last5.iloc[::-1].itertuples()],
        "form_str": "".join(last5["res"].tolist()[::-1]),
        "last10": {"gm": _avg(last10, "gf"), "gs": _avg(last10, "ga"), "remates": _avg(last10, "sf"),
                   "remates_contra": _avg(last10, "sa"), "remates_baliza": _avg(last10, "sotf"),
                   "remates_baliza_contra": _avg(last10, "sota"), "cantos": _avg(last10, "cf"),
                   "cantos_contra": _avg(last10, "ca"), "amarelos": _avg(last10, "yc"),
                   "over25": round(float(((last10["gf"] + last10["ga"]) > 2.5).mean()), 2),
                   "ambas_marcam": round(float(((last10["gf"] > 0) & (last10["ga"] > 0)).mean()), 2),
                   "sem_sofrer": round(float((last10["ga"] == 0).mean()), 2)},
        "venue": {"label": "em casa" if venue == "C" else "fora", "j": int(len(at_venue)),
                  "v": int((at_venue["res"] == "V").sum()), "e": int((at_venue["res"] == "E").sum()),
                  "d": int((at_venue["res"] == "D").sum()), "gm": _avg(at_venue, "gf"), "gs": _avg(at_venue, "ga")},
        "rest_days": int((before - t["date"].iloc[-1]).days),
        "last_match": t["date"].iloc[-1].strftime("%Y-%m-%d"),
    }


def h2h(df: pd.DataFrame, home: str, away: str, before: pd.Timestamp, n: int = 5) -> list[dict]:
    d = df[(df["date"] < before) & (((df["home"] == home) & (df["away"] == away)) | ((df["home"] == away) & (df["away"] == home)))]
    d = d.dropna(subset=["fthg", "ftag"]).sort_values("date").tail(n)
    return [{"date": r.date.strftime("%Y-%m-%d"), "home": r.home, "away": r.away, "score": f"{int(r.fthg)}-{int(r.ftag)}"}
            for r in d.iloc[::-1].itertuples()]


def build_contexts(df: pd.DataFrame, matches: list[dict], tm, season: int, elo_ratings: dict[str, float]) -> dict[str, dict]:
    """{match_id: contexto}. Equipas de taças são procuradas pelo nome nas ligas (quando conhecidas)."""
    tables: dict[str, list[dict]] = {}
    team_comp: dict[str, str] = {}
    cur = df[df["season"] == season]
    for comp, g in cur.groupby("comp"):
        tables[comp] = league_table(df, comp, season)
        for team in set(g["home"]) | set(g["away"]):
            team_comp[team] = comp
    out = {}
    for m in matches:
        h, a = m.get("fd_home"), m.get("fd_away")
        if config.COMP_BY_KEY[m["comp"]].tier == 0 and tm is not None:
            h = h or tm.cup(m["home"])[0]
            a = a or tm.cup(m["away"])[0]
        before = pd.Timestamp(m["kickoff"])
        if df["date"].dt.tz is None:
            before = before.tz_convert(None)
        elif before.tzinfo is None:
            before = before.tz_localize("UTC")
        ctx = {"home": None, "away": None, "h2h": [], "elo": None}
        for side, team, venue in (("home", h, "C"), ("away", a, "F")):
            if team:
                c = team_context(df, team, venue, before, tables.get(team_comp.get(team, "")))
                if c:
                    c["league"] = config.COMP_BY_KEY[team_comp[team]].name if team in team_comp else None
                    ctx[side] = c
        if h and a:
            ctx["h2h"] = h2h(df, h, a, before)
        # Elo só é comparável dentro do mesmo país (as ligas são ajustadas em separado)
        same_country = team_comp.get(h, "x")[:3] == team_comp.get(a, "y")[:3]
        if same_country and h in elo_ratings and a in elo_ratings:
            ctx["elo"] = [round(elo_ratings[h]), round(elo_ratings[a])]
        out[m["id"]] = ctx
    return out
