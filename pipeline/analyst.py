"""Analista IA: faz a leitura de TODOS os jogos das próximas 48 h, como faria uma pessoa (momento, estilo,
abordagem provável de cada equipa, notícias). Nos jogos com aposta de valor explica a lógica da aposta e pode
VETÁ-LA quando há uma razão concreta contra (ex.: ausências importantes, rotação, motivação); não cria apostas.

Fornecedores grátis, por ordem: Gemini (Google AI Studio, GEMINI_API_KEY) e Groq (GROQ_API_KEY), ambos pela
API compatível com OpenAI. Dois níveis de modelo:
- "forte" (ex.: Gemini Flash, poucos pedidos grátis por dia): jogos com aposta, um jogo por pedido;
- "leve" (ex.: Gemini Flash-Lite, centenas de pedidos por dia): os outros jogos, em grupos de 5 por pedido.
Sem chave, com o limite esgotado ou com falha, a leitura é escrita a partir das estatísticas (sem IA).
As leituras ficam em cache (data/state/analyses.json) e são refeitas quando as apostas do jogo mudam ou passam
20 h (na prática: lida na véspera e atualizada no dia do jogo).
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
TIERS = ("forte", "leve")

PROVIDERS = [
    # nome, variável da chave, URL base (compatível com OpenAI), modelos por nível (por ordem de preferência),
    # intervalo mínimo entre pedidos por nível (segundos; limites por minuto do plano grátis)
    ("gemini", "GEMINI_API_KEY", "https://generativelanguage.googleapis.com/v1beta/openai",
     {"forte": ["gemini-flash-latest", "gemini-3-flash", "gemini-2.5-flash", "gemini-flash-lite-latest"],
      "leve": ["gemini-flash-lite-latest", "gemini-3-flash-lite", "gemini-2.5-flash-lite", "gemini-flash-latest"]},
     {"forte": 13.0, "leve": 4.5}),
    ("groq", "GROQ_API_KEY", "https://api.groq.com/openai/v1",
     {"forte": ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "qwen/qwen3-32b", "openai/gpt-oss-20b"],
      "leve": ["llama-3.3-70b-versatile", "openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.1-8b-instant"]},
     {"forte": 2.5, "leve": 2.5}),
]

_INTRO = """És um analista de futebol experiente que escreve em português de Portugal.
Fazes a leitura de cada jogo como um olheiro e um apostador profissional: momento e classificação de cada equipa,
estilo de jogo (deduzido das estatísticas e do que sabes do clube e do treinador), abordagem provável de cada
equipa a ESTE jogo (o que precisa, como vai entrar e jogar), e as notícias recentes (lesões, castigos, rotação,
treinador, motivação, calendário).

Regras:
- Usa apenas os factos dados (estatísticas e títulos de notícias) e conhecimento geral sólido sobre os clubes.
  O teu conhecimento pode estar desatualizado (treinadores, plantéis): se uma notícia contradiz o que sabes, vale a
  notícia; se não tens a certeza de quem é o treinador, não o nomeies.
- Nunca inventes lesões, onzes, declarações ou números. Se não há notícias sobre ausências, diz que não há informação.
- Escreve de forma direta e concreta, com números quando ajudam. Sem frases feitas.
"""
_VETO = """- As apostas foram escolhidas porque a odd paga mais do que a probabilidade justa do mercado. O preço já reflete
  a informação pública, por isso o veto deve ser RARO: só vetas com uma razão concreta e específica que afete
  diretamente aquela aposta (ex.: avançado principal fora numa aposta em mais golos; equipa vai poupar titulares;
  equipa já sem nada em jogo). Dúvidas vagas => "neutro". Se os factos apoiam a aposta => "confirma".
"""
_SHAPE = """"resumo": "%s",
 "casa": {"momento": "1-2 frases", "estilo": "1-2 frases", "abordagem": "1-2 frases sobre como deve entrar e jogar este jogo"},
 "fora": {"momento": "...", "estilo": "...", "abordagem": "..."},
 "chaves": ["3 a 5 fatores decisivos, curtos"],
 "noticias": [{"equipa": "casa|fora|jogo", "texto": "facto relevante tirado de um título"}],
 "confianca": 1"""
_CONF = '\n"confianca" (1 a 5) mede quanta informação útil havia para analisar, não a probabilidade de um resultado.'

SYSTEM_BETS = (_INTRO + _VETO + "\nResponde APENAS com um objeto JSON válido, com esta forma:\n{"
               + _SHAPE % "2 a 4 frases sobre o jogo e a lógica das apostas"
               + ',\n "apostas": [{"key": "a key exata da aposta", "veredito": "confirma|neutro|veto", "razao": "1-2 frases"}]}'
               + _CONF)
SYSTEM_READS = (_INTRO + "\nVais receber vários jogos. Faz a leitura completa de CADA um, sem misturar jogos."
                + "\nResponde APENAS com um objeto JSON válido, com esta forma:\n"
                + '{"jogos": [{"id": "o id exato do jogo",\n '
                + _SHAPE % "2 a 4 frases: como se antevê o jogo e como cada equipa deve entrar"
                + "}]}" + _CONF)


# ------------------------------------------------------------------ cliente LLM grátis
class LLM:
    def __init__(self):
        provs = [(n, os.environ.get(k, "").strip(), url, models, gaps) for n, k, url, models, gaps in PROVIDERS]
        self.providers = [p for p in provs if p[1]]
        self.model: dict[tuple[str, str], str | None] = {}
        self.ids: dict[str, set[str]] = {}
        self.dead: set[str] = set()                   # fornecedor sem chave válida
        self.exhausted: set[tuple[str, str]] = set()  # (fornecedor, nível) sem pedidos (limite diário)
        self.last: dict[tuple[str, str], float] = {}
        self.calls = 0

    def available(self, tier: str) -> bool:
        tiers = TIERS if tier == "forte" else (tier,)
        return any(p[0] not in self.dead and (p[0], t) not in self.exhausted for p in self.providers for t in tiers)

    def _pick_model(self, name: str, key: str, url: str, models: list[str], tier: str) -> str | None:
        if (name, tier) in self.model:
            return self.model[(name, tier)]
        env = f"{name.upper()}_MODEL" + ("" if tier == "forte" else "_LEVE")
        chosen = os.environ.get(env, "").strip() or None
        if not chosen:
            if name not in self.ids:
                ids: set[str] = set()
                try:
                    r = requests.get(f"{url}/models", headers={"Authorization": f"Bearer {key}"}, timeout=30)
                    if r.ok:
                        ids = {m["id"].removeprefix("models/") for m in r.json().get("data", [])}
                except (requests.RequestException, ValueError, KeyError):
                    pass
                self.ids[name] = ids
            ids = self.ids[name]
            chosen = next((m for m in models if m in ids), None) if ids else models[0]
        self.model[(name, tier)] = chosen
        log.info("analista: %s (%s) -> modelo %s", name, tier, chosen)
        return chosen

    def _pace(self, slot: tuple[str, str], gap: float) -> None:
        wait = self.last.get(slot, 0) + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self.last[slot] = time.monotonic()

    def chat(self, system: str, user: str, tier: str = "forte") -> tuple[str, str] | None:
        """Devolve (texto, "fornecedor:modelo") ou None se nenhum fornecedor respondeu.
        O nível "forte" recorre ao "leve" quando o forte esgota."""
        tiers = TIERS if tier == "forte" else (tier,)
        for t in tiers:
            for name, key, url, models_by_tier, gaps in self.providers:
                slot = (name, t)
                if name in self.dead or slot in self.exhausted:
                    continue
                models = models_by_tier[t]
                model = self._pick_model(name, key, url, models, t)
                if not model:
                    self.exhausted.add(slot)
                    continue
                res = self._post(name, key, url, model, models, slot, gaps[t], system, user)
                if res is not None:
                    return res
        return None

    def _post(self, name, key, url, model, models, slot, gap, system, user) -> tuple[str, str] | None:
        body = {"model": model, "temperature": 0.3, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        for _ in range(3):
            self._pace(slot, gap)
            try:
                r = requests.post(f"{url}/chat/completions", json=body, timeout=240,
                                  headers={"Authorization": f"Bearer {key}"})
            except requests.RequestException as e:
                log.warning("analista %s: %s", name, e)
                time.sleep(5)
                continue
            self.calls += 1
            if r.status_code == 429:  # limite do plano grátis: espera, tenta de novo, depois desiste deste nível
                try:
                    wait = min(float(r.headers.get("retry-after") or 20), 60)
                except ValueError:
                    wait = 20
                log.info("analista %s: limite atingido, espera %.0fs", slot, wait)
                time.sleep(wait)
                continue
            err = r.text[:400].lower()
            if r.status_code == 400 and "response_format" in body and ("response_format" in err or "json" in err):
                body.pop("response_format")  # alguns modelos não aceitam o modo JSON
                continue
            if not r.ok:
                log.warning("analista %s: HTTP %s %s", slot, r.status_code, r.text[:300])
                if r.status_code == 404 and model in models[:-1]:
                    # modelo inexistente: passa ao seguinte da lista na próxima chamada
                    self.model[slot] = models[models.index(model) + 1]
                elif r.status_code in (401, 403) or "api key" in err or "api_key" in err:
                    self.dead.add(name)
                elif r.status_code == 404:
                    self.exhausted.add(slot)
                return None
            try:
                return r.json()["choices"][0]["message"]["content"] or "", f"{name}:{model}"
            except (ValueError, KeyError, IndexError):
                return None
        self.exhausted.add(slot)  # esgotou as tentativas (limite diário, por exemplo)
        return None


# ------------------------------------------------------------------ entrada para o modelo
def _team_txt(c: dict | None) -> dict | None:
    if not c:
        return None
    return {k: c[k] for k in ("team", "league", "table", "form", "last10", "venue", "rest_days") if k in c}


def _probs_1x2(m: dict) -> tuple[float, float, float, str] | None:
    """(casa, empate, fora, origem): mercado (Pinnacle sem margem) se houver, senão o nosso modelo."""
    for src, fld in (("pinnacle", "p"), ("modelo", "p_model")):
        d = {e.get("side"): e.get(fld) for e in m["entries"]
             if e["market"] == "1x2" and e["source"] == src and e.get(fld) is not None}
        if all(k in d for k in ("1", "X", "2")):
            return d["1"], d["X"], d["2"], src
    return None


def _market_summary(m: dict) -> dict:
    out = {e["label"]: round(e["p"], 3) for e in m["entries"]
           if e["source"] == "pinnacle" and e["market"] in ("1x2", "ou", "ah") and e.get("p") is not None}
    if not out:
        pr = _probs_1x2(m)
        if pr:
            out = {f"Vitória {m['home']} (modelo)": round(pr[0], 3), "Empate (modelo)": round(pr[1], 3),
                   f"Vitória {m['away']} (modelo)": round(pr[2], 3)}
    return out


def _match_data(m: dict, ctx: dict, news: dict) -> dict:
    comp = config.COMP_BY_KEY[m["comp"]]
    return {
        "id": m["id"], "jogo": f"{m['home']} vs {m['away']}", "competicao": comp.name, "inicio_utc": m["kickoff"],
        "casa": _team_txt(ctx.get("home")), "fora": _team_txt(ctx.get("away")),
        "confrontos_diretos": ctx.get("h2h"), "elo_casa_fora": ctx.get("elo"),
        "modelo_golos_esperados": m["model"].get("xg"), "modelo_cantos_esperados": m["model"].get("corners"),
        "probabilidades_justas": _market_summary(m),
        "noticias": {k: [f"[{n['date']}] {n['title']} ({n['source']})" for n in v] for k, v in news.items()},
    }


_NOTES = ("Notas: 'form' está do mais recente para o mais antigo (V/E/D, C=casa F=fora); 'last10' são médias dos "
          "últimos 10 jogos da liga; o modelo e o mercado não veem as notícias.\n\n")


def build_prompt(m: dict, ctx: dict, news: dict, picks: list[dict]) -> str:
    data = _match_data(m, ctx, news)
    data["apostas_a_avaliar"] = [{"key": p["key"], "aposta": p["label"], "probabilidade_justa": p["p"],
                                  "odd_minima": p["min_odd"], "melhor_odd": p["best"]["odd"] if p["best"] else None}
                                 for p in picks]
    return "Analisa este jogo. " + _NOTES + json.dumps(data, ensure_ascii=False)


def build_batch_prompt(items: list[tuple[dict, dict, dict]]) -> str:
    data = {"jogos": [_match_data(m, ctx, news) for m, ctx, news in items]}
    return f"Faz a leitura destes {len(items)} jogos. " + _NOTES + json.dumps(data, ensure_ascii=False)


def _json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        a = json.loads(m.group(0))
    except ValueError:
        return None
    return a if isinstance(a, dict) else None


def _clean(a: dict, pick_keys: list[str]) -> dict | None:
    if not isinstance(a, dict) or not isinstance(a.get("resumo"), str) or not a["resumo"].strip():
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


def parse_analysis(text: str, pick_keys: list[str]) -> dict | None:
    a = _json(text)
    return _clean(a, pick_keys) if a else None


def parse_batch(text: str, ids: list[str]) -> dict[str, dict]:
    a = _json(text)
    jogos = (a or {}).get("jogos")
    if not isinstance(jogos, list):
        return {}
    out = {}
    for j in jogos:
        if isinstance(j, dict) and j.get("id") in ids and j["id"] not in out:
            c = _clean(j, [])
            if c:
                out[j["id"]] = c
    return out


# ------------------------------------------------------------------ leitura automática (sem IA)
def _pct(x: float) -> str:
    return f"{round(x * 100)}%"


def _num(x) -> str:
    return f"{x:.1f}".replace(".", ",")


def _form_counts(c: dict) -> tuple[int, int, int]:
    f = [x["res"] for x in c.get("form") or []]
    return f.count("V"), f.count("E"), f.count("D")


def _streak(c: dict) -> str:
    f = [x["res"] for x in c.get("form") or []]
    if not f:
        return ""
    unbeaten = next((i for i, r in enumerate(f) if r == "D"), len(f))
    winless = next((i for i, r in enumerate(f) if r == "V"), len(f))
    wins = next((i for i, r in enumerate(f) if r != "V"), len(f))
    losses = next((i for i, r in enumerate(f) if r != "D"), len(f))
    if wins >= 3:
        return f"vem de {wins} vitórias seguidas"
    if losses >= 3:
        return f"vem de {losses} derrotas seguidas"
    if unbeaten >= 4:
        return f"está invicta há {unbeaten} jogos" if unbeaten < len(f) else f"não perdeu nenhum dos últimos {unbeaten} jogos"
    if winless >= 4:
        return f"não ganha há {winless} jogos" if winless < len(f) else f"não ganhou nenhum dos últimos {winless} jogos"
    return ""


def _momento(c: dict | None) -> str:
    if not c:
        return "Sem dados desta equipa no nosso histórico (liga fora da nossa base)."
    parts = []
    t = c.get("table")
    if t:
        pos, of = t["pos"], t["of"]
        zone = ("no topo da tabela" if pos <= 3 else "na zona de descida" if pos > of - 3
                else "na metade de cima" if pos <= of // 2 else "na metade de baixo")
        parts.append(f"{pos}.º da {c.get('league') or 'liga'} com {t['pts']} pontos em {t['j']} jogos, {zone}")
    v, e, d = _form_counts(c)
    if v + e + d:
        s = f"{v}V {e}E {d}D nos últimos {v + e + d} jogos"
        st = _streak(c)
        parts.append(f"{s} ({st})" if st else s)
    ven = c.get("venue") or {}
    if ven.get("j", 0) >= 3:
        parts.append(f"{ven['label']} soma {ven['v']}V {ven['e']}E {ven['d']}D")
    if not parts:
        return ""
    s = "; ".join(parts)
    return s[0].upper() + s[1:] + "."


def _estilo(c: dict | None) -> str:
    if not c:
        return ""
    l10 = c.get("last10") or {}
    bits = []
    r, rc = l10.get("remates"), l10.get("remates_contra")
    if r is not None and rc is not None:
        if r - rc >= 3:
            bits.append(f"costuma ter mais iniciativa do que o adversário ({_num(r)} remates feitos contra "
                        f"{_num(rc)} sofridos por jogo)")
        elif rc - r >= 3:
            bits.append(f"concede mais do que cria ({_num(r)} remates feitos e {_num(rc)} sofridos por jogo), "
                        "sinal de equipa que passa muito tempo a defender")
        else:
            bits.append(f"jogos equilibrados em remates ({_num(r)} feitos, {_num(rc)} sofridos por jogo)")
    gm, gs = l10.get("gm"), l10.get("gs")
    if gm is not None:
        if gm >= 1.8:
            bits.append(f"ataque produtivo ({_num(gm)} golos por jogo)")
        elif gm <= 0.9:
            bits.append(f"dificuldades a marcar ({_num(gm)} golos por jogo)")
    if gs is not None:
        if gs <= 0.9:
            bits.append(f"defesa sólida ({_num(gs)} golos sofridos por jogo)")
        elif gs >= 1.7:
            bits.append(f"defesa permeável ({_num(gs)} golos sofridos por jogo)")
    o = l10.get("over25")
    if o is not None:
        if o >= 0.6:
            bits.append(f"jogos abertos: {_pct(o)} dos últimos 10 com mais de 2,5 golos")
        elif o <= 0.35:
            bits.append(f"jogos fechados: só {_pct(o)} dos últimos 10 com mais de 2,5 golos")
    if not bits:
        return ""
    s = "; ".join(bits)
    return s[0].upper() + s[1:] + "."


def _abordagem(p_self: float, p_opp: float, c: dict | None, opp: dict | None) -> str:
    if abs(p_self - p_opp) < 0.08:
        s = (f"Jogo equilibrado ({_pct(p_self)} contra {_pct(p_opp)}): deve entrar com cautela, "
             "sem se expor, e procurar o erro do adversário.")
    elif p_self >= 0.57:
        s = (f"Grande favorita ({_pct(p_self)} de vitória): deve assumir o jogo, ter mais bola "
             "e empurrar o adversário para trás.")
    elif p_self > p_opp:
        s = f"Favorita ({_pct(p_self)} contra {_pct(p_opp)}): deve tomar a iniciativa, mas sem margem para facilitar."
    elif p_self >= 0.22:
        s = (f"Parte em desvantagem ({_pct(p_self)} contra {_pct(p_opp)}): deve ser compacta, defender em bloco "
             "e procurar as transições e as bolas paradas.")
    else:
        s = (f"Muito em desvantagem ({_pct(p_self)} de vitória): é provável que defenda baixo "
             "e aposte quase tudo no contra-ataque.")
    rest, rest_opp = (c or {}).get("rest_days"), (opp or {}).get("rest_days")
    if rest is not None and rest_opp is not None and rest <= 3 and rest_opp - rest >= 2:
        s += f" Tem só {rest} dias de descanso, contra {rest_opp} do adversário: possível rotação ou desgaste."
    return s


def _h2h_line(ctx: dict, home: str, away: str) -> str:
    h2h = ctx.get("h2h") or []
    th = (ctx.get("home") or {}).get("team")
    if not h2h or not th:
        return ""
    w = d = l = 0
    for g in h2h:
        try:
            a, b = (int(x) for x in g["score"].split("-"))
        except (ValueError, KeyError, AttributeError):
            continue
        if a == b:
            d += 1
        elif (a > b) == (g.get("home") == th):
            w += 1
        else:
            l += 1
    if not w + d + l:
        return ""
    return f"Confrontos diretos (últimos {w + d + l}): {w} vitórias do {home}, {l} do {away} e {d} empates"


def _chaves(m: dict, ctx: dict) -> list[str]:
    h, a = ctx.get("home"), ctx.get("away")
    out = []
    if h and a and h.get("rest_days") is not None and a.get("rest_days") is not None:
        diff = h["rest_days"] - a["rest_days"]
        if abs(diff) >= 2:
            who = m["home"] if diff > 0 else m["away"]
            out.append(f"{who} com mais {abs(diff)} dias de descanso")
        elif max(h["rest_days"], a["rest_days"]) <= 3:
            lo, hi = sorted((h["rest_days"], a["rest_days"]))
            out.append(f"Calendário apertado: as duas equipas com {lo if lo == hi else f'{lo}–{hi}'} dias de descanso")
    line = _h2h_line(ctx, m["home"], m["away"])
    if line:
        out.append(line)
    if h and a:
        lh, la = h.get("last10") or {}, a.get("last10") or {}
        bh, ba = lh.get("ambas_marcam"), la.get("ambas_marcam")
        if bh is not None and ba is not None and (bh + ba) / 2 >= 0.6:
            out.append(f"Ambas marcam em {_pct(bh)} e {_pct(ba)} dos últimos 10 jogos de cada equipa")
        ch, ca = lh.get("cantos"), la.get("cantos")
        if ch is not None and ca is not None and ch + ca >= 12:
            out.append(f"Equipas com muitos cantos ({_num(ch)} e {_num(ca)} por jogo)")
        sh, sa = lh.get("sem_sofrer"), la.get("sem_sofrer")
        if sh is not None and sh >= 0.5:
            out.append(f"{m['home']} não sofreu golos em {_pct(sh)} dos últimos 10 jogos")
        if sa is not None and sa >= 0.5:
            out.append(f"{m['away']} não sofreu golos em {_pct(sa)} dos últimos 10 jogos")
    return out[:5]


def automatic(m: dict, ctx: dict, picks: list[dict]) -> dict:
    """Leitura escrita a partir das estatísticas, sem IA (sem notícias e sem veredito sobre as apostas)."""
    h, a = ctx.get("home"), ctx.get("away")
    pr = _probs_1x2(m)
    xg = m["model"].get("xg")
    resumo = []
    if pr:
        ph, pd, pa, src = pr
        who = "segundo o mercado" if src == "pinnacle" else "segundo o nosso modelo"
        if ph - pa >= 0.08:
            resumo.append(f"{m['home']} parte como favorito {who} ({_pct(ph)} de vitória, contra {_pct(pa)} "
                          f"do {m['away']} e {_pct(pd)} de empate).")
        elif pa - ph >= 0.08:
            resumo.append(f"{m['away']} parte como favorito {who}, mesmo fora ({_pct(pa)} de vitória, contra "
                          f"{_pct(ph)} do {m['home']} e {_pct(pd)} de empate).")
        else:
            resumo.append(f"Jogo equilibrado {who}: {_pct(ph)} para o {m['home']}, {_pct(pa)} para o "
                          f"{m['away']} e {_pct(pd)} de empate.")
    for c, name in ((h, m["home"]), (a, m["away"])):
        st = _streak(c) if c else ""
        if st:
            resumo.append(f"O {name} {st}.")
    if xg:
        tot = xg[0] + xg[1]
        kind = " — jogo com golos à vista" if tot >= 3.0 else " — jogo de poucos golos" if tot <= 2.2 else ""
        resumo.append(f"O modelo espera {_num(xg[0])} – {_num(xg[1])} golos{kind}.")
    if not resumo:
        resumo.append(f"{m['home']} – {m['away']}: sem dados suficientes para uma leitura estatística.")

    def side(c, opp, p_self, p_opp):
        return {"momento": _momento(c), "estilo": _estilo(c),
                "abordagem": _abordagem(p_self, p_opp, c, opp) if pr else ""}

    return {
        "resumo": " ".join(resumo),
        "casa": side(h, a, pr[0] if pr else 0, pr[2] if pr else 0),
        "fora": side(a, h, pr[2] if pr else 0, pr[0] if pr else 0),
        "chaves": _chaves(m, ctx), "noticias": [],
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
    """Junta `analysis` a todos os jogos das próximas 48 h e aos jogos com aposta de valor, `verdict` a cada
    aposta e `context` a todos os jogos. Jogos mais distantes ficam com `analysis` = None (leitura na véspera)."""
    cache = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else {}
    llm, news = LLM(), News()
    by_match: dict[str, list[dict]] = {}
    for p in picks["value"]:
        by_match.setdefault(p["id"], []).append(p)
    stamp = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    window = now + timedelta(hours=config.ANALYST_WINDOW_HOURS)
    stats = {"ia_apostas": 0, "ia_leituras": 0, "cache": 0, "auto": 0, "na_vespera": 0, "provider": None}

    def store(m: dict, an: dict, fp: str) -> None:
        an.setdefault("created", stamp)
        cache[m["id"]] = {"fingerprint": fp, "created": an["created"], "kickoff": m["kickoff"], "analysis": an}
        m["analysis"] = an

    def news_for(m: dict, ctx: dict) -> dict:
        return news.for_match(m["home"], m["away"], _country(ctx.get("home")), _country(ctx.get("away")))

    bets, reads, auto_only = [], [], []
    for m in matches:
        m["analysis"] = None
        mp = by_match.get(m["id"], [])
        ko = parse_time(m["kickoff"])
        old = cache.get(m["id"])
        if ko <= now:  # jogo já começou: fica a última leitura (ou a automática)
            if old:
                m["analysis"] = old["analysis"]
                stats["cache"] += 1
            else:
                auto_only.append(m)
            continue
        if not mp and ko > window:
            stats["na_vespera"] += 1
            continue
        if (old and old["fingerprint"] == _fingerprint(mp) and old["analysis"].get("source") != "automatico"
                and now - parse_time(old["created"]) < timedelta(hours=config.ANALYST_REFRESH_HOURS)):
            m["analysis"] = old["analysis"]
            stats["cache"] += 1
            continue
        (bets if mp else reads).append(m)

    # 1) jogos com aposta: modelo forte, um jogo por pedido, por ordem de início e vantagem
    bets.sort(key=lambda m: (m["kickoff"], -max(p["edge"] or 0 for p in by_match[m["id"]])))
    for m in bets:
        if not (llm.available("forte") and stats["ia_apostas"] < config.ANALYST_MAX_BETS):
            break
        mp, ctx = by_match[m["id"]], contexts.get(m["id"], {})
        nw = news_for(m, ctx)
        res = llm.chat(SYSTEM_BETS, build_prompt(m, ctx, nw, mp), "forte")
        an = parse_analysis(res[0], [p["key"] for p in mp]) if res else None
        if an:
            an.update(source=res[1], links=[n for v in nw.values() for n in v][:12])
            stats["ia_apostas"] += 1
            stats["provider"] = res[1]
            store(m, an, _fingerprint(mp))
        elif res:
            log.warning("analista: resposta inválida para %s – %s", m["home"], m["away"])

    # 2) restantes jogos: modelo leve, em grupos
    reads.sort(key=lambda m: m["kickoff"])
    todo = reads[: config.ANALYST_MAX_READS]
    for i in range(0, len(todo), config.ANALYST_BATCH):
        if not llm.available("leve"):
            break
        items = []
        for m in todo[i:i + config.ANALYST_BATCH]:
            ctx = contexts.get(m["id"], {})
            items.append((m, ctx, news_for(m, ctx)))
        pending = items
        for _attempt in range(2):  # uma segunda tentativa só com os jogos que faltaram na resposta
            res = llm.chat(SYSTEM_READS, build_batch_prompt(pending), "leve")
            if not res:
                break
            got = parse_batch(res[0], [m["id"] for m, _, _ in pending])
            for m, _, nw in pending:
                if m["id"] in got:
                    an = got[m["id"]]
                    an.update(source=res[1], links=[n for v in nw.values() for n in v][:12])
                    stats["ia_leituras"] += 1
                    stats["provider"] = stats["provider"] or res[1]
                    store(m, an, "")
            pending = [x for x in pending if x[0]["id"] not in got]
            if not pending:
                break
            log.warning("analista: %d jogo(s) em falta na resposta do grupo", len(pending))

    # 3) o que ficou sem IA: leitura automática a partir das estatísticas
    for m in bets + reads + auto_only:
        if m["analysis"] is None:
            mp = by_match.get(m["id"], [])
            an = automatic(m, contexts.get(m["id"], {}), mp)
            an["source"] = "automatico"
            stats["auto"] += 1
            store(m, an, _fingerprint(mp))

    for m in matches:
        m["context"] = contexts.get(m["id"])
        for p in by_match.get(m["id"], []):
            v = (m["analysis"] or {}).get("apostas", {}).get(p["key"])
            p["verdict"], p["verdict_reason"] = (v["veredito"], v["razao"]) if v else (None, None)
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
