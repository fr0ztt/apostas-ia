"""Execução diária (GitHub Actions): dados → Poisson de golos → odds → alertas → histórico → JSON do site.

Uso: python -m pipeline.run_daily [--no-odds] [--backtest]
"""
from __future__ import annotations

import argparse
import json
import logging
from datetime import datetime, timezone

import pandas as pd

from . import analyst, backtest, config, context, history, walkforward
from .models.cups import CupModel, calibrate
from .models.ratings import fit_ratings
from .names import TeamMap
from .predict import build_alerts, build_matches
from .sources import clubelo, footballdata, openfootball
from .sources.oddsapi import OddsAPI, load_snapshots, parse_time

log = logging.getLogger("run_daily")


def _write(name: str, obj) -> None:
    config.WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.WEB_DATA_DIR / name).write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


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
    for comp in config.DOMESTIC:
        for e in events.get(comp.odds_key, []):
            tm.domestic(e["home_team"], comp.country), tm.domestic(e["away_team"], comp.country)
    if tm.unmatched:
        log.warning("equipas sem correspondência (adicionar a pipeline/aliases.json): %s", sorted(tm.unmatched))

    # 4. Poisson de golos: ataque e defesa de cada equipa, hoje
    goals = {cc: fit_ratings(g, ts_now) for cc, g in df.groupby(df["comp"].str[:3])}

    # 5. taças europeias
    cup_hist = openfootball.load_cup_results()
    elo = clubelo.load_ratings(now.date())
    cup = CupModel(elo, tm, goals, calibrate(cup_hist))
    log.info("ClubElo: %s", "ok" if elo is not None else "indisponível (taças só com Pinnacle)")

    # 6. previsões e alertas
    matches = build_matches(events, snapshots, tm, goals, cup, now)
    alerts = build_alerts(matches)
    log.info("jogos: %d | com preço da Pinnacle: %d | alertas: %d", len(matches),
             sum(m["goals"]["source"] == "pinnacle" for m in matches), len(alerts))

    # 7. contexto, notícias e analista IA (explica e pode vetar)
    contexts = context.build_contexts(df, matches, tm, season)
    an = analyst.analyse(matches, alerts, contexts, now)
    log.info("analista: %s", an)

    # 8. histórico
    hist = history.load()
    settled = history.settle(hist, df, api if api.key else None, now)
    added = history.record(hist, alerts, {m["id"]: m for m in matches}, now)
    history.save(hist)
    log.info("histórico: +%d novas, %d liquidadas", added, settled)

    # 9. backtest (semanal)
    if force_backtest or _backtest_age_days(now) > 6.5:
        _write("backtest.json", {"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                 **backtest.run(walkforward.run(df), df)})

    # 10. ficheiros do site
    meta = {"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "credits_remaining": api.state.get("remaining"),
            "clubelo": elo is not None,
            "competitions": [{"key": c.key, "name": c.name, "flag": c.flag, "tier": c.tier} for c in config.COMPETITIONS],
            "edges": {"line": config.EDGE_LINE, "near": config.EDGE_NEAR, "far": config.EDGE_FAR}, "kelly_fraction": config.KELLY_FRACTION, "kelly_cap": config.KELLY_CAP,
            "user_books": config.USER_BOOKS,
            "odds_range": [config.VALUE_ODDS_MIN, config.VALUE_ODDS_MAX],
            "analyst": _analyst_source(matches)}
    _write("meta.json", meta)
    _write("matches.json", matches)
    _write("alerts.json", alerts)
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


def _backtest_age_days(now: datetime) -> float:
    """Idade do backtest pela data escrita no ficheiro (no GitHub Actions a data do ficheiro é sempre a do checkout)."""
    try:
        bt = json.loads((config.WEB_DATA_DIR / "backtest.json").read_text(encoding="utf-8"))
        return (now - parse_time(bt["generated_at"])).total_seconds() / 86400 if "calibration" in bt else float("inf")
    except (OSError, ValueError, KeyError):
        return float("inf")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-odds", action="store_true", help="não pede odds novas (usa as guardadas)")
    ap.add_argument("--backtest", action="store_true", help="força o recálculo do backtest")
    a = ap.parse_args()
    main(fetch_odds=not a.no_odds, force_backtest=a.backtest)
