"""The Odds API: calendário (grátis) e odds de golos (mais/menos) com controlo de créditos.

A chave vem da variável ODDS_API_KEY e é enviada no cabeçalho x-api-key.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone

import requests

from .. import config

log = logging.getLogger(__name__)
STATE_FILE = config.STATE_DIR / "odds_state.json"
SNAP_DIR = config.STATE_DIR / "odds"
COST_PER_FETCH = len(config.ODDS_MARKETS.split(",")) * len(config.ODDS_REGIONS.split(","))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class OddsAPI:
    def __init__(self, api_key: str | None = None):
        self.key = api_key or os.environ.get("ODDS_API_KEY", "")
        self.session = requests.Session()
        self.session.headers.update({"x-api-key": self.key, "Accept-Encoding": "gzip"})
        self.state = self._load_state()

    # ------------------------------------------------------------ estado / créditos
    def _load_state(self) -> dict:
        if STATE_FILE.exists():
            return json.loads(STATE_FILE.read_text())
        return {"remaining": None, "updated": None, "last_fetch": {}}

    def save_state(self) -> None:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(self.state, indent=1, sort_keys=True))

    def _get(self, path: str, params: dict | None = None):
        r = self.session.get(f"{config.ODDS_API_BASE}{path}", params=params or {}, timeout=60)
        if "x-requests-remaining" in r.headers:
            try:
                self.state["remaining"] = int(float(r.headers["x-requests-remaining"]))
                self.state["used"] = int(float(r.headers.get("x-requests-used", 0)))
                self.state["updated"] = _iso(_now())
            except ValueError:
                pass
        r.raise_for_status()
        return r.json()

    def credits_reserve(self, now: datetime) -> int:
        """Créditos a guardar para os restantes dias do mês ."""
        nxt = (now.replace(day=1) + timedelta(days=32)).replace(day=1)
        days_left = max((nxt.date() - now.date()).days - 1, 0)
        return config.ODDS_RESERVE_PER_DAY * days_left

    # ------------------------------------------------------------ endpoints
    def events(self, sport_key: str) -> list[dict]:
        """Próximos jogos (não gasta créditos)."""
        try:
            return self._get(f"/sports/{sport_key}/events", {"dateFormat": "iso"})
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 404:
                return []  # competição fora de época
            raise

    def odds(self, sport_key: str) -> list[dict]:
        return self._get(f"/sports/{sport_key}/odds", {
            "regions": config.ODDS_REGIONS, "markets": config.ODDS_MARKETS,
            "oddsFormat": "decimal", "dateFormat": "iso",
        })

    def scores(self, sport_key: str, days_from: int = 3) -> list[dict]:
        return self._get(f"/sports/{sport_key}/scores", {"daysFrom": days_from, "dateFormat": "iso"})

    # ------------------------------------------------------------ atualização diária
    def refresh(self, now: datetime | None = None) -> dict[str, list[dict]]:
        """Atualiza calendário de todas as competições e, dentro do orçamento, as odds
        das que têm jogos nas próximas ODDS_WINDOW_HOURS. Devolve {sport_key: eventos}."""
        now = now or _now()
        all_events: dict[str, list[dict]] = {}
        candidates = []
        for comp in config.COMPETITIONS:
            try:
                ev = self.events(comp.odds_key)
            except requests.RequestException as e:
                log.warning("eventos %s falharam: %s", comp.odds_key, e)
                ev = []
            horizon = now + timedelta(days=config.EVENTS_DAYS_AHEAD)
            ev = [e for e in ev if now - timedelta(hours=3) <= parse_time(e["commence_time"]) <= horizon]
            all_events[comp.odds_key] = ev
            soon = [parse_time(e["commence_time"]) for e in ev
                    if now <= parse_time(e["commence_time"]) <= now + timedelta(hours=config.ODDS_WINDOW_HOURS)]
            if not soon:
                continue
            last = self.state["last_fetch"].get(comp.odds_key)
            if last and now - parse_time(last) < timedelta(hours=config.ODDS_MIN_REFRESH_HOURS):
                continue
            candidates.append((min(soon), comp.odds_key))

        for _, key in sorted(candidates):  # primeiro as competições com jogos mais cedo
            remaining = self.state.get("remaining")
            if remaining is not None and remaining - COST_PER_FETCH < self.credits_reserve(now):
                log.warning("orçamento: %s sem odds hoje (restam %s créditos)", key, remaining)
                continue
            try:
                data = self.odds(key)
            except requests.RequestException as e:
                log.warning("odds %s falharam: %s", key, e)
                continue
            self.state["last_fetch"][key] = _iso(now)
            save_snapshot(key, data, now)
            log.info("odds %s: %d jogos (restam %s créditos)", key, len(data), self.state.get("remaining"))
        self.save_state()
        return all_events


def save_snapshot(sport_key: str, data: list[dict], now: datetime) -> None:
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    (SNAP_DIR / f"{sport_key}.json").write_text(json.dumps({"fetched_at": _iso(now), "events": data}))


def load_snapshots() -> dict[str, dict]:
    """{event_id: evento com odds + 'fetched_at'}."""
    out = {}
    if not SNAP_DIR.exists():
        return out
    for f in SNAP_DIR.glob("*.json"):
        snap = json.loads(f.read_text())
        for e in snap["events"]:
            e["fetched_at"] = snap["fetched_at"]
            out[e["id"]] = e
    return out


# ------------------------------------------------------------------ leitura das odds de um evento
def parse_totals(event: dict) -> dict[str, dict[float, tuple[float, float]]]:
    """{casa: {linha: (odd mais, odd menos)}} — só o mercado de golos."""
    out: dict[str, dict[float, tuple[float, float]]] = {}
    for b in event.get("bookmakers", []):
        if b["key"] in config.EXCLUDED_BOOKMAKERS:
            continue
        for m in b.get("markets", []):
            if m["key"] != "totals":
                continue
            sides: dict[float, dict[str, float]] = {}
            for o in m.get("outcomes", []):
                if "point" in o and o.get("price", 0) > 1:
                    sides.setdefault(float(o["point"]), {})[o["name"].lower()] = float(o["price"])
            lines = {ln: (s["over"], s["under"]) for ln, s in sides.items() if "over" in s and "under" in s}
            if lines:
                out[b["key"]] = lines
    return out
