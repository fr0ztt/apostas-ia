"""Histórico das apostas de "Valor" sugeridas e o seu rendimento real.

Cada aposta é registada na PRIMEIRA vez que aparece como valor (odds desse momento) e liquidada
depois do jogo: ligas nacionais com os resultados do football-data, taças com o /scores do The Odds API.
O rendimento é calculado com stake fixa de 1 unidade, à odd mínima (o que garantidamente conseguiste
se seguiste a regra) e à melhor odd indicada.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

import pandas as pd

from . import config
from .models import markets as mk
from .sources.oddsapi import OddsAPI, parse_time

log = logging.getLogger(__name__)
HISTORY_FILE = config.STATE_DIR / "history.json"


def load() -> list[dict]:
    return json.loads(HISTORY_FILE.read_text(encoding="utf-8")) if HISTORY_FILE.exists() else []


def save(hist: list[dict]) -> None:
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(hist, ensure_ascii=False, indent=0), encoding="utf-8")


def record(hist: list[dict], value_picks: list[dict], matches_by_id: dict[str, dict], now: datetime,
           highlight_ids: set[str] | None = None) -> int:
    """Regista apostas novas. Até ao início do jogo, atualiza o veredito do analista e se é destaque
    (fica o último estado antes do jogo, que é o que o site mostrou por último)."""
    highlight_ids = highlight_ids or set()
    by_pid = {h["pick_id"]: h for h in hist}
    known = set(by_pid)
    added = 0
    current = {f"{v['id']}|{v['key']}": v for v in value_picks}
    for pid, h in by_pid.items():
        if h["status"] == "pendente" and parse_time(h["kickoff"]) > now and pid in current:
            h["verdict"] = current[pid].get("verdict")
            h["verdict_reason"] = current[pid].get("verdict_reason")
            h["highlight"] = h.get("highlight") or pid in highlight_ids
    for v in value_picks:
        pid = f"{v['id']}|{v['key']}"
        if pid in known or parse_time(v["kickoff"]) <= now:
            continue
        mt = matches_by_id.get(v["id"], {})
        hist.append({
            "pick_id": pid, "event_id": v["id"], "comp": v["comp"], "kickoff": v["kickoff"],
            "home": v["home"], "away": v["away"], "fd_home": mt.get("fd_home"), "fd_away": mt.get("fd_away"),
            "market": v["market"], "side": v["side"], "line": v["line"], "label": v["label"],
            "p": v["p"], "fair": v["fair"], "min_odd": v["min_odd"], "best": v["best"], "ref": v["ref"],
            "edge": v["edge"], "flagged_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "verdict": v.get("verdict"), "verdict_reason": v.get("verdict_reason"), "highlight": pid in highlight_ids,
            "status": "pendente", "score": None, "result": None, "profit_min": None, "profit_best": None,
        })
        known.add(pid)
        added += 1
    return added


def _settle_one(h: dict, hg: int, ag: int) -> None:
    sel = h["side"]
    if h["market"] == "ah":
        res = mk.settle("ah", sel, h["line"], hg, ag)
    elif h["market"] == "ou":
        res = mk.settle("ou", sel, h["line"], hg, ag)
    else:
        res = mk.settle(h["market"], sel, None, hg, ag)
    h["score"] = f"{hg}-{ag}"
    h["result"] = res
    h["status"] = {1.0: "ganha", 0.5: "meia ganha", 0.0: "devolvida", -0.5: "meia perdida", -1.0: "perdida"}[res]
    h["profit_min"] = round(mk.profit(h["min_odd"], res), 4)
    h["profit_best"] = round(mk.profit(h["best"]["odd"], res), 4) if h.get("best") else None


def settle(hist: list[dict], results: pd.DataFrame, api: OddsAPI | None, now: datetime) -> int:
    """results: jogos do football-data (com fd_home/fd_away). Devolve nº de apostas liquidadas."""
    n = 0
    pending = [h for h in hist if h["status"] == "pendente" and parse_time(h["kickoff"]) < now - timedelta(hours=2)]
    if not pending:
        return 0
    res = results.copy()
    res["day"] = res["date"].dt.date
    idx = {(r.home, r.away): r for r in res[res["date"] > pd.Timestamp(now) - pd.Timedelta(days=20)].itertuples()}
    cup_scores: dict[str, dict] = {}
    for h in pending:
        comp = config.COMP_BY_KEY[h["comp"]]
        if comp.tier > 0:
            r = idx.get((h["fd_home"], h["fd_away"]))
            if r is not None and abs((r.date - pd.Timestamp(parse_time(h["kickoff"]))).days) <= 2:
                _settle_one(h, int(r.fthg), int(r.ftag)); n += 1
        else:
            if api is None or parse_time(h["kickoff"]) < now - timedelta(days=3):
                continue
            if comp.odds_key not in cup_scores:
                try:
                    cup_scores[comp.odds_key] = {s["id"]: s for s in api.scores(comp.odds_key, 3)}
                except Exception as e:  # noqa: BLE001
                    log.warning("scores %s: %s", comp.odds_key, e)
                    cup_scores[comp.odds_key] = {}
            s = cup_scores[comp.odds_key].get(h["event_id"])
            if s and s.get("completed") and s.get("scores"):
                sc = {x["name"]: int(x["score"]) for x in s["scores"]}
                if h["home"] in sc and h["away"] in sc:
                    _settle_one(h, sc[h["home"]], sc[h["away"]]); n += 1
    # jogos que nunca foram liquidados (ex.: adiados) ao fim de 10 dias
    for h in hist:
        if h["status"] == "pendente" and parse_time(h["kickoff"]) < now - timedelta(days=10):
            h["status"] = "sem resultado"
    return n


def summary(hist: list[dict]) -> dict:
    done = [h for h in hist if h["result"] is not None]

    def agg(rows):
        if not rows:
            return {"n": 0}
        pm = [r["profit_min"] for r in rows]
        pb = [r["profit_best"] for r in rows if r["profit_best"] is not None]
        wins = sum(1 for r in rows if r["result"] > 0)
        return {"n": len(rows), "wins": wins, "hit": round(wins / len(rows), 4),
                "profit_min": round(sum(pm), 2), "roi_min": round(sum(pm) / len(rows), 4),
                "profit_best": round(sum(pb), 2), "roi_best": round(sum(pb) / max(len(pb), 1), 4),
                "avg_odd": round(sum(r["min_odd"] for r in rows) / len(rows), 3)}

    vetoed = [h for h in done if h.get("verdict") == "veto"]
    by_verdict = {v: agg([h for h in done if (h.get("verdict") or "sem análise") == v])
                  for v in ("confirma", "neutro", "veto", "sem análise")}
    by_verdict = {k: v for k, v in by_verdict.items() if v["n"]}
    highlights = agg([h for h in done if h.get("highlight")])
    done = [h for h in done if h.get("verdict") != "veto"]  # o registo principal é o que o site recomenda
    by_comp = {c: agg([h for h in done if h["comp"] == c]) for c in sorted({h["comp"] for h in done})}
    by_market = {m: agg([h for h in done if h["market"] == m]) for m in sorted({h["market"] for h in done})}
    curve, acc = [], 0.0
    for h in sorted(done, key=lambda x: x["kickoff"]):
        acc += h["profit_min"]
        curve.append({"t": h["kickoff"][:10], "u": round(acc, 2)})
    return {"total": agg(done), "by_comp": by_comp, "by_market": by_market, "curve": curve,
            "by_verdict": by_verdict, "highlights": highlights, "vetoed": agg(vetoed),
            "pending": sum(1 for h in hist if h["status"] == "pendente")}
