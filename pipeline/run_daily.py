"""Execução diária (GitHub Actions): dados → modelo → odds → previsões → histórico → JSON do site.

Uso: python -m pipeline.run_daily [--no-odds] [--backtest]
"""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import analyst, backtest, config, context, history, walkforward
from .features import build_features
from .models import combiner
from .models.cups import CupModel, calibrate
from .models.elo import run_elo
from .models.ratings import fit_ratings
from .names import TeamMap
from .predict import DomesticModel, build_combos, build_matches, build_picks
from .sources import clubelo, footballdata, openfootball
from .sources.oddsapi import OddsAPI, load_snapshots, parse_time

log = logging.getLogger("run_daily")


def _write(name: str, obj) -> None:
    config.WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.WEB_DATA_DIR / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def _y(d: pd.DataFrame) -> np.ndarray:
    return np.select([d["fthg"] > d["ftag"], d["fthg"] == d["ftag"]], [0, 1], 2)


def main(fetch_odds: bool = True, force_backtest: bool = False) -> None:
    now = datetime.now(timezone.utc)
    ts_now = pd.Timestamp(now)
    season = footballdata.current_season(now.date())

    # 1. resultados históricos
    df = footballdata.load_all_matches(refresh_current=True)
    log.info("jogos históricos: %d", len(df))

    # 2. calendário e odds
    api = OddsAPI()
    if fetch_odds and api.key:
        events = api.refresh(now)
    else:
        events = {c.odds_key: [] for c in config.COMPETITIONS}
        for e in load_snapshots().values():
            events.setdefault(e["sport_key"], []).append(e)
    snapshots = load_snapshots()

    # 3. nomes das equipas
    recent = df[df["season"] >= season - 1]
    fd_by_country = {cc: sorted(set(g["home"]) | set(g["away"])) for cc, g in recent.groupby(recent["comp"].str[:3])}
    tm = TeamMap(config.STATE_DIR / "team_map.json", fd_by_country)
    upcoming = []
    for comp in config.DOMESTIC:
        for e in events.get(comp.odds_key, []):
            k = parse_time(e["commence_time"])
            h, a = tm.domestic(e["home_team"], comp.country), tm.domestic(e["away_team"], comp.country)
            if h and a and k >= now:
                upcoming.append({"match_id": f"{comp.key}|{k.strftime('%Y-%m-%d')}|{h}|{a}", "date": pd.Timestamp(k),
                                 "comp": comp.key, "season": season, "home": h, "away": a})
    up = pd.DataFrame(upcoming).drop_duplicates("match_id") if upcoming else pd.DataFrame(columns=["match_id"])
    if tm.unmatched:
        log.warning("equipas sem correspondência (adicionar a pipeline/aliases.json): %s", sorted(tm.unmatched))

    # 4. ratings de hoje (golos, cantos, 1.ª parte)
    goals, corners = {}, {}
    for cc, g in df.groupby(df["comp"].str[:3]):
        goals[cc] = fit_ratings(g, ts_now)
        gc = g.dropna(subset=["hc", "ac"])
        if len(gc) > 300:
            corners[cc] = fit_ratings(gc, ts_now, "hc", "ac", ridge=4.0, estimate_rho=False)
    ht = walkforward.ht_ratios(df)

    # 5. combinador LightGBM (treinado nas previsões fora da amostra)
    wf = walkforward.run(df)
    feats = build_features(pd.concat([df, up], ignore_index=True) if len(up) else df)
    train = combiner.add_poisson_features(wf).merge(feats, on="match_id").merge(df[["match_id", "fthg", "ftag"]], on="match_id")
    booster = combiner.train_combiner(train, _y(train))
    lgbm_1x2 = {}
    if len(up):
        rows = []
        for r in up.itertuples():
            gr = goals[r.comp[:3]]
            lh, la = gr.lambdas(r.comp, r.home, r.away)
            rows.append({"match_id": r.match_id, "lam_h": lh, "lam_a": la, "rho": gr.rho,
                         "n_h": gr.n_games.get(r.home, 0.0), "n_a": gr.n_games.get(r.away, 0.0)})
        upf = combiner.add_poisson_features(pd.DataFrame(rows)).merge(feats, on="match_id")
        probs = combiner.blended_1x2(booster, upf)
        lgbm_1x2 = dict(zip(upf["match_id"], probs))
    dom = DomesticModel(goals, corners, ht, lgbm_1x2)

    # 6. taças europeias
    cup_hist = openfootball.load_cup_results()
    elo = clubelo.load_ratings(now.date())
    cup = CupModel(elo, tm, goals, calibrate(cup_hist))
    log.info("ClubElo: %s", "ok" if elo is not None else "indisponível (taças só com Pinnacle)")

    # 7. previsões e apostas
    matches = build_matches(events, snapshots, tm, dom, cup, now)
    picks = build_picks(matches)
    log.info("jogos: %d | valor: %d | prováveis: %d", len(matches), len(picks["value"]), len(picks["safe"]))

    # 7b. contexto, notícias e analista IA (explica e pode vetar); destaques do dia
    _, elo_now = run_elo(df, {c.key: c.tier for c in config.DOMESTIC})
    contexts = context.build_contexts(df, matches, tm, season, elo_now)
    an = analyst.analyse(matches, picks, contexts, now)
    log.info("analista: %s", an)
    not_vetoed = [p for p in picks["value"] if p.get("verdict") != "veto"]
    picks["highlights"] = analyst.highlights(picks["value"], now)
    picks["combos"] = build_combos(not_vetoed)

    # 8. histórico
    hist = history.load()
    settled = history.settle(hist, df, api if api.key else None, now)
    added = history.record(hist, picks["value"], {m["id"]: m for m in matches}, now,
                           {p["id"] + "|" + p["key"] for p in picks["highlights"]})
    history.save(hist)
    log.info("histórico: +%d novas, %d liquidadas", added, settled)

    # 9. backtest (semanal)
    bt_file = config.WEB_DATA_DIR / "backtest.json"
    stale = not bt_file.exists() or (now.timestamp() - bt_file.stat().st_mtime) > 6.5 * 86400
    if force_backtest or stale:
        _write("backtest.json", {"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                 "value": backtest.value_strategy(df),
                                 "accuracy": backtest.model_accuracy(oos_model_probs(train), df)})

    # 10. ficheiros do site
    meta = {"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "credits_remaining": api.state.get("remaining"),
            "clubelo": elo is not None,
            "competitions": [{"key": c.key, "name": c.name, "flag": c.flag, "tier": c.tier} for c in config.COMPETITIONS],
            "min_edge": config.MIN_EDGE, "kelly_fraction": config.KELLY_FRACTION, "kelly_cap": config.KELLY_CAP,
            "user_books": config.USER_BOOKS,
            "odds_range": [config.VALUE_ODDS_MIN, config.VALUE_ODDS_MAX],
            "analyst": _analyst_source(matches)}
    _write("meta.json", meta)
    _write("matches.json", matches)
    _write("picks.json", picks)
    _write("history.json", {"summary": history.summary(hist), "items": sorted(hist, key=lambda h: h["kickoff"], reverse=True)})
    tm.save()
    api.save_state()


def _analyst_source(matches: list[dict]) -> str | None:
    """Fornecedor da maioria das análises mostradas (ou "automatico" se nenhuma foi feita por IA)."""
    srcs = [m["analysis"]["source"] for m in matches if m.get("analysis")]
    ia = [s for s in srcs if s != "automatico"]
    if ia:
        return max(set(ia), key=ia.count)
    return "automatico" if srcs else None


def oos_model_probs(train: pd.DataFrame) -> pd.DataFrame:
    """Probabilidades do modelo final fora da amostra, treinando só com épocas anteriores."""
    out = []
    y = _y(train)
    for s in sorted(train["season"].unique()):
        if s < 2020:
            continue
        tr, te = train["season"] < s, train["season"] == s
        b = combiner.train_combiner(train[tr], y[tr.to_numpy()])
        q = combiner.blended_1x2(b, train[te])
        out.append(pd.DataFrame({"match_id": train.loc[te, "match_id"].to_numpy(), "season": s,
                                 "q1": q[:, 0], "qX": q[:, 1], "q2": q[:, 2]}))
    return pd.concat(out, ignore_index=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-odds", action="store_true", help="não pede odds novas (usa as guardadas)")
    ap.add_argument("--backtest", action="store_true", help="força o recálculo do backtest")
    a = ap.parse_args()
    main(fetch_odds=not a.no_odds, force_backtest=a.backtest)
