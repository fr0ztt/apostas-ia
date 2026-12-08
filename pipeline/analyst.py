"""Analista IA: lê estatísticas e notícias de cada jogo com aposta de valor e escreve a lógica por trás dela,
como faria uma pessoa (momento, estilo, abordagem provável de cada equipa). Pode VETAR uma aposta quando há
uma razão concreta contra (ex.: ausências importantes, rotação, motivação); não cria apostas novas.

Fornecedores grátis, por ordem: Gemini (Google AI Studio, GEMINI_API_KEY) e Groq (GROQ_API_KEY), ambos pela
API compatível com OpenAI. Sem chave ou com falha, usa um texto automático feito a partir das estatísticas.
As análises ficam em cache (data/state/analyses.json) e só são refeitas quando as apostas do jogo mudam
ou passam 20 h.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from datetime import datetime, timedelta

import requests

from . import config
from .sources.news import News
from .sources.oddsapi import parse_time

log = logging.getLogger(__name__)
CACHE_FILE = config.STATE_DIR / "analyses.json"
VERDICTS = ("confirma", "neutro", "veto")

PROVIDERS = [
    # nome, variável da chave, URL base (compatível com OpenAI), modelos por ordem de preferência
    ("gemini", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai",
     ["gemini-flash-latest", "gemini-3-flash", "gemini-2.5-flash", "gemini-flash-lite-latest", "gemini-2.5-flash-lite"]),
    ("groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1",
     ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "qwen/qwen3-32b", "openai/gpt-oss-20b"]),
]

SYSTEM = """És um analista de futebol experiente que escreve em português de Portugal.
Analisas cada jogo como um olheiro e um apostador profissional: momento e classificação de cada equipa,
estilo de jogo (deduzido das estatísticas e do que sabes do clube e do treinador), abordagem provável de cada
equipa a ESTE jogo (o que precisa, como vai jogar), e as notícias recentes (lesões, castigos, rotação, treinador,
motivação, calendário).

Regras:
- Usa apenas os factos dados (estatísticas e títulos de notícias) e conhecimento geral sólido sobre os clubes.
  O teu conhecimento pode estar desatualizado: se uma notícia contradiz o que sabes, vale a notícia.
- Nunca inventes lesões, onzes, declarações ou números. Se não há notícias sobre ausências, diz que não há informação.
- As apostas foram escolhidas porque a odd paga mais do que a probabilidade justa do mercado. O preço já reflete
  a informação pública, por isso o veto deve ser RARO: só vetas com uma razão concreta e específica que afete
  diretamente aquela aposta (ex.: avançado principal fora numa aposta em mais golos; equipa vai poupar titulares;
  equipa já sem nada em jogo). Dúvidas vagas => "neutro". Se os factos apoiam a aposta => "confirma".
- Escreve de forma direta e concreta, com números quando ajudam. Sem frases feitas.

Responde APENAS com um objeto JSON válido, com esta forma:
{"resumo": "2 a 4 frases sobre o jogo e a lógica das apostas",
 "casa": {"momento": "1-2 frases", "estilo": "1-2 frases", "abordagem": "1-2 frases sobre como deve encarar este jogo"},
 "fora": {"momento": "...", "estilo": "...", "abordagem": "..."},
 "chaves": ["3 a 5 fatores decisivos, curtos"],
 "noticias": [{"equipa": "casa|fora|jogo", "texto": "facto relevante tirado de um título"}],
 "apostas": [{"key": "a key exata da aposta", "veredito": "confirma|neutro|veto", "razao": "1-2 frases"}],
 "confianca": 1}
"confianca" (1 a 5) mede quanta informação útil havia para analisar, não a probabilidade da aposta."""


# ------------------------------------------------------------------ cliente LLM grátis
class LLM:
    def __init__(self):
        provs = [(n, os.environ.get(k, "").strip(), url, models) for n, k, url, models in PROVIDERS]
        self.providers = [p for p in provs if p[1]]
        self.model: dict[str, str | None] = {}
        self.dead: set[str] = set()
        self.calls = 0

    @property
    def available(self) -> bool:
        return any(p[0] not in self.dead for p in self.providers)

    def _pick_model(self, name: str, key: str, url: str, models: list[str]) -> str | None:
        if name in self.model:
            return self.model[name]
        chosen = os.environ.get(f"{name.upper()}_MODEL", "").strip() or None
        if not chosen:
            ids: set[str] = set()
            try:
                r = requests.get(f"{url}/models", headers={"Authorization": f"Bearer {key}"}, timeout=30)
                if r.ok:
                    ids = {m["id"].removeprefix("models/") for m in r.json().get("data", [])}
            except (requests.RequestException, ValueError, KeyError):
                pass
            chosen = next((m for m in models if m in ids), None) if ids else models[0]
        self.model[name] = chosen
        log.info("analista: %s -> modelo %s", name, chosen)
        return chosen

    def chat(self, system: str, user: str) -> tuple[str, str] | None:
        """Devolve (texto, "fornecedor:modelo") ou None se nenhum fornecedor respondeu."""
        for name, key, url, models in self.providers:
            if name in self.dead:
                continue
            model = self._pick_model(name, key, url, models)
            if not model:
                self.dead.add(name)
                continue
            body = {"model": model, "temperature": 0.3, "response_format": {"type": "json_object"},
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
            for _ in range(3):
                try:
                    r = requests.post(f"{url}/chat/completions", json=body, timeout=180,
                                      headers={"Authorization": f"Bearer {key}"})
                except requests.RequestException as e:
                    log.warning("analista %s: %s", name, e)
                    time.sleep(5)
                    continue
                self.calls += 1
                if r.status_code == 429:  # limite do plano grátis: espera, tenta de novo, depois muda de fornecedor
                    try:
                        wait = min(float(r.headers.get("retry-after") or 20), 60)
                    except ValueError:
                        wait = 20
                    log.info("analista %s: limite atingido, espera %.0fs", name, wait)
                    time.sleep(wait)
                    continue
                err = r.text[:400].lower()
                if r.status_code == 400 and "response_format" in body and ("response_format" in err or "json" in err):
                    body.pop("response_format")  # alguns modelos não aceitam o modo JSON
                    continue
                if not r.ok:
                    log.warning("analista %s: HTTP %s %s", name, r.status_code, r.text[:300])
                    if r.status_code == 404 and model in models[:-1]:
                        # modelo inexistente: passa ao seguinte da lista na próxima chamada
                        self.model[name] = models[models.index(model) + 1]
                    elif r.status_code in (401, 403, 404) or "api key" in err or "api_key" in err:
                        self.dead.add(name)
                    break
                try:
                    return r.json()["choices"][0]["message"]["content"] or "", f"{name}:{model}"
                except (ValueError, KeyError, IndexError):
                    break
            else:
                self.dead.add(name)  # esgotou as tentativas (limite diário, por exemplo)
        return None


# ------------------------------------------------------------------ entrada para o modelo
def _team_txt(c: dict | None) -> dict | None:
    if not c:
        return None
    return {k: c[k] for k in ("team", "league", "table", "form", "last10", "venue", "rest_days") if k in c}


def _market_summary(m: dict) -> dict:
    return {e["label"]: round(e["p"], 3) for e in m["entries"]
            if e["source"] == "pinnacle" and e["market"] in ("1x2", "ou", "ah")}


def build_prompt(m: dict, ctx: dict, news: dict, picks: list[dict]) -> str:
    comp = config.COMP_BY_KEY[m["comp"]]
    data = {
        "jogo": f"{m['home']} vs {m['away']}", "competicao": comp.name, "inicio_utc": m["kickoff"],
        "casa": _team_txt(ctx.get("home")), "fora": _team_txt(ctx.get("away")),
        "confrontos_diretos": ctx.get("h2h"), "elo_casa_fora": ctx.get("elo"),
        "modelo_golos_esperados": m["model"].get("xg"), "modelo_cantos_esperados": m["model"].get("corners"),
        "probabilidades_justas_mercado": _market_summary(m),
        "noticias": {k: [f"[{n['date']}] {n['title']} ({n['source']})" for n in v] for k, v in news.items()},
        "apostas_a_avaliar": [{"key": p["key"], "aposta": p["label"], "probabilidade_justa": p["p"],
                               "odd_minima": p["min_odd"], "melhor_odd": p["best"]["odd"] if p["best"] else None}
                              for p in picks],
    }
    return ("Analisa este jogo. Notas: 'form' está do mais recente para o mais antigo (V/E/D, C=casa F=fora); "
            "'last10' são médias dos últimos 10 jogos da liga; o modelo e o mercado não veem as notícias.\n\n"
            + json.dumps(data, ensure_ascii=False))


def parse_analysis(text: str, pick_keys: list[str]) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        a = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(a, dict) or not isinstance(a.get("resumo"), str):
        return None
    verdicts = {}
    for b in a.get("apostas") or []:
        if isinstance(b, dict) and b.get("key") in pick_keys and b.get("veredito") in VERDICTS:
            verdicts[b["key"]] = {"veredito": b["veredito"], "razao": str(b.get("razao", ""))[:400]}

    def side(s):
        return {k: str(s.get(k, ""))[:400] for k in ("momento", "estilo", "abordagem")} if isinstance(s, dict) else None

    try:
        conf = int(a.get("confianca", 3))
    except (TypeError, ValueError):
        conf = 3
    return {
        "resumo": a["resumo"][:1200],
        "casa": side(a.get("casa")), "fora": side(a.get("fora")),
        "chaves": [str(x)[:200] for x in (a.get("chaves") or [])][:5],
        "noticias": [{"equipa": str(n.get("equipa", "jogo")), "texto": str(n.get("texto", ""))[:300]}
                     for n in (a.get("noticias") or []) if isinstance(n, dict) and n.get("texto")][:6],
        "apostas": {k: verdicts.get(k, {"veredito": "neutro", "razao": "Sem comentário do analista."}) for k in pick_keys},
        "confianca": max(1, min(5, conf)),
    }


# ------------------------------------------------------------------ texto automático (sem IA)
def _desc(c: dict | None, name: str) -> str:
    if not c:
        return f"{name}: sem dados da liga no nosso histórico."
    parts = []
    if c.get("table"):
        t = c["table"]
        parts.append(f"{t['pos']}.º de {t['of']} ({t['pts']} pts em {t['j']} jogos)")
    parts.append(f"forma {c['form_str']}")
    l10 = c["last10"]
    parts.append(f"{l10['gm']} golos marcados e {l10['gs']} sofridos por jogo nos últimos 10")
    v = c["venue"]
    if v["j"]:
        parts.append(f"{v['label']}: {v['v']}V {v['e']}E {v['d']}D")
    return f"{name}: " + ", ".join(parts) + "."


def _style(c: dict | None) -> str:
    if not c or not c["last10"].get("remates"):
        return ""
    l10 = c["last10"]
    return (f"{l10['remates']} remates ({l10['remates_baliza']} à baliza) e {l10['cantos']} cantos por jogo; "
            f"{round(l10['over25'] * 100)}% dos últimos 10 jogos com mais de 2.5 golos.")


def automatic(m: dict, ctx: dict, picks: list[dict]) -> dict:
    h, a = ctx.get("home"), ctx.get("away")
    xg = m["model"].get("xg")
    resumo = f"{_desc(h, m['home'])} {_desc(a, m['away'])}"
    if xg:
        resumo += f" O modelo espera {xg[0]:.2f} – {xg[1]:.2f} golos."
    return {
        "resumo": resumo,
        "casa": {"momento": _desc(h, m["home"]), "estilo": _style(h), "abordagem": ""},
        "fora": {"momento": _desc(a, m["away"]), "estilo": _style(a), "abordagem": ""},
        "chaves": [], "noticias": [],
        "apostas": {},  # sem IA não há veredito
        "confianca": 1,
    }


# ------------------------------------------------------------------ orquestração
def _fingerprint(picks: list[dict]) -> str:
    return hashlib.sha1("|".join(sorted(p["key"] for p in picks)).encode()).hexdigest()[:12]


def _country(ctx_side: dict | None) -> str | None:
    league = (ctx_side or {}).get("league")
    return next((c.country for c in config.DOMESTIC if c.name == league), None)


def analyse(matches: list[dict], picks: dict, contexts: dict, now: datetime) -> dict:
    """Junta `analysis` aos jogos com apostas de valor, `verdict` a cada aposta e `context` a todos os jogos."""
    cache = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
    llm, news = LLM(), News()
    by_match: dict[str, list[dict]] = {}
    for p in picks["value"]:
        by_match.setdefault(p["id"], []).append(p)
    ordered = sorted((m for m in matches if m["id"] in by_match),
                     key=lambda m: (m["kickoff"], -max(p["edge"] or 0 for p in by_match[m["id"]])))
    stats = {"ia": 0, "cache": 0, "auto": 0, "provider": None}
    for m in ordered:
        mp = by_match[m["id"]]
        keys = [p["key"] for p in mp]
        fp = _fingerprint(mp)
        old = cache.get(m["id"])
        ctx = contexts.get(m["id"], {})
        fresh = bool(old and old["fingerprint"] == fp and old["analysis"].get("source") != "automatico"
                     and now - parse_time(old["created"]) < timedelta(hours=config.ANALYST_REFRESH_HOURS))
        if fresh:
            an = old["analysis"]
            stats["cache"] += 1
        else:
            an = None
            if llm.available and stats["ia"] < config.ANALYST_MAX_PER_RUN:
                nw = news.for_match(m["home"], m["away"], _country(ctx.get("home")), _country(ctx.get("away")))
                res = llm.chat(SYSTEM, build_prompt(m, ctx, nw, mp))
                if res:
                    an = parse_analysis(res[0], keys)
                    if an:
                        an["source"] = res[1]
                        an["links"] = [n for v in nw.values() for n in v][:12]
                        stats["ia"] += 1
                        stats["provider"] = res[1]
                    else:
                        log.warning("analista: resposta inválida para %s – %s", m["home"], m["away"])
            if an is None:
                an = automatic(m, ctx, mp)
                an["source"] = "automatico"
                stats["auto"] += 1
            an["created"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
            cache[m["id"]] = {"fingerprint": fp, "created": an["created"], "kickoff": m["kickoff"], "analysis": an}
        m["analysis"] = an
        for p in mp:
            v = an["apostas"].get(p["key"])
            p["verdict"], p["verdict_reason"] = (v["veredito"], v["razao"]) if v else (None, None)
    for m in matches:
        m["context"] = contexts.get(m["id"])
    cache = {k: v for k, v in cache.items() if parse_time(v["kickoff"]) > now - timedelta(days=2)}
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), encoding="utf-8")
    stats["calls"], stats["news_failures"] = llm.calls, news.failures
    return stats


def highlights(value: list[dict], now: datetime) -> list[dict]:
    """Destaques: as 3–5 melhores apostas não vetadas (uma por jogo), primeiro nas próximas 36 h."""
    ok = sorted((p for p in value if p.get("verdict") != "veto"), key=lambda x: -(x["edge"] or 0))
    out: list[dict] = []
    for horizon in (36, 24 * 7):
        seen = {p["id"] for p in out}
        for p in ok:
            if len(out) >= config.HIGHLIGHTS_MAX:
                break
            if p["id"] in seen or parse_time(p["kickoff"]) > now + timedelta(hours=horizon):
                continue
            out.append(p)
            seen.add(p["id"])
        if len(out) >= config.HIGHLIGHTS_MIN:
            break
    return out
