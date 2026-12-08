"""Notícias recentes de cada jogo, de fontes grátis e sem chave: RSS do Google News (e Bing News como alternativa).

Só usamos títulos, fonte, data e link (é o que o RSS dá). Chegam para lesões, castigos, treinadores,
rotação e contexto ("jogo decisivo", "crise", etc.), que o analista IA depois interpreta.
"""
from __future__ import annotations

import logging
import time
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import requests

log = logging.getLogger(__name__)

# idioma / país do Google News e palavra para "futebol" em cada língua
LANG = {
    "ENG": ("en-GB", "GB", "football"), "ESP": ("es", "ES", "fútbol"), "FRA": ("fr", "FR", "football"),
    "GER": ("de", "DE", "Fußball"), "ITA": ("it", "IT", "calcio"), "POR": ("pt-PT", "PT", "futebol"),
}
DEFAULT_LANG = ("en-GB", "GB", "football")
UA = {"User-Agent": "Mozilla/5.0 (compatible; apostas-ia/1.0)"}


def _parse_rss(text: str, limit: int) -> list[dict]:
    items = []
    root = ET.fromstring(text)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        if not title:
            continue
        src = it.find("source")
        source = src.text.strip() if src is not None and src.text else ""
        if source and title.endswith(" - " + source):  # o Google acrescenta " - Fonte" ao título
            title = title[: -len(source) - 3]
        pub = it.findtext("pubDate")
        try:
            date = parsedate_to_datetime(pub).strftime("%Y-%m-%d") if pub else None
        except (TypeError, ValueError):
            date = None
        items.append({"title": title, "source": source, "date": date, "link": (it.findtext("link") or "").strip()})
        if len(items) >= limit:
            break
    return items


class News:
    def __init__(self, session: requests.Session | None = None, pause: float = 1.0):
        self.s = session or requests.Session()
        self.s.headers.update(UA)
        self.pause = pause
        self.failures = 0

    def _get(self, url: str) -> str | None:
        try:
            r = self.s.get(url, timeout=20)
            time.sleep(self.pause)
            if r.status_code == 200 and "<rss" in r.text[:500]:
                return r.text
            log.debug("notícias: HTTP %s em %s", r.status_code, url)
        except requests.RequestException as e:
            log.debug("notícias: %s", e)
        self.failures += 1
        return None

    def search(self, query: str, country: str | None, days: int = 4, limit: int = 8) -> list[dict]:
        hl, gl, _ = LANG.get(country or "", DEFAULT_LANG)
        q = quote_plus(f"{query} when:{days}d")
        text = self._get(f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={gl}:{hl.split('-')[0]}")
        if text is None:  # alternativa
            text = self._get(f"https://www.bing.com/news/search?q={quote_plus(query)}&format=rss&setlang={hl}")
        if text is None:
            return []
        try:
            return _parse_rss(text, limit)
        except ET.ParseError:
            return []

    def for_match(self, home: str, away: str, home_country: str | None, away_country: str | None) -> dict:
        """Notícias do jogo (as duas equipas juntas) e de cada equipa na sua língua."""
        word_h = LANG.get(home_country or "", DEFAULT_LANG)[2]
        word_a = LANG.get(away_country or "", DEFAULT_LANG)[2]
        out = {
            "match": self.search(f'"{home}" "{away}"', home_country, days=5, limit=8),
            "home": self.search(f'"{home}" {word_h}', home_country, days=3, limit=8),
            "away": self.search(f'"{away}" {word_a}', away_country, days=3, limit=8),
        }
        seen, dedup = set(), {}
        for k, items in out.items():  # sem títulos repetidos entre listas
            dedup[k] = []
            for it in items:
                key = it["title"].lower()
                if key not in seen:
                    seen.add(key)
                    dedup[k].append(it)
        return dedup
