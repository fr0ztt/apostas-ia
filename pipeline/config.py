"""Configuração central: competições, fontes e parâmetros do modelo."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
STATE_DIR = DATA_DIR / "state"          # estado persistente (commitado): histórico, créditos, cache de odds
WEB_DATA_DIR = ROOT / "web" / "data"    # JSON lido pelo site

FD_BASE = "https://www.football-data.co.uk/mmz4281"
FD_FIXTURES = "https://www.football-data.co.uk/fixtures.csv"
ODDS_API_BASE = "https://api.the-odds-api.com/v4"
CLUBELO_BASE = "http://api.clubelo.com"   # o ClubElo só serve HTTP
OPENFOOTBALL_BASE = "https://raw.githubusercontent.com/openfootball/champions-league/master"

FIRST_SEASON = 2016  # 2016/17


@dataclass(frozen=True)
class Competition:
    key: str            # identificador interno
    name: str           # nome mostrado no site
    country: str        # código de país (ClubElo / openfootball) ou "EUR"
    tier: int           # 1, 2 ou 0 (taças europeias)
    fd_code: str | None         # código football-data.co.uk
    odds_key: str               # sport key do The Odds API
    flag: str = ""


COMPETITIONS: list[Competition] = [
    Competition("POR1", "Liga Portugal", "POR", 1, "P1", "soccer_portugal_primeira_liga", "🇵🇹"),
    Competition("ESP1", "La Liga", "ESP", 1, "SP1", "soccer_spain_la_liga", "🇪🇸"),
    Competition("ESP2", "La Liga 2", "ESP", 2, "SP2", "soccer_spain_segunda_division", "🇪🇸"),
    Competition("FRA1", "Ligue 1", "FRA", 1, "F1", "soccer_france_ligue_one", "🇫🇷"),
    Competition("FRA2", "Ligue 2", "FRA", 2, "F2", "soccer_france_ligue_two", "🇫🇷"),
    Competition("ENG1", "Premier League", "ENG", 1, "E0", "soccer_epl", "🏴󠁧󠁢󠁥󠁮󠁧󠁿"),
    Competition("ENG2", "Championship", "ENG", 2, "E1", "soccer_efl_champ", "🏴󠁧󠁢󠁥󠁮󠁧󠁿"),
    Competition("GER1", "Bundesliga", "GER", 1, "D1", "soccer_germany_bundesliga", "🇩🇪"),
    Competition("GER2", "2. Bundesliga", "GER", 2, "D2", "soccer_germany_bundesliga2", "🇩🇪"),
    Competition("ITA1", "Serie A", "ITA", 1, "I1", "soccer_italy_serie_a", "🇮🇹"),
    Competition("ITA2", "Serie B", "ITA", 2, "I2", "soccer_italy_serie_b", "🇮🇹"),
    Competition("UCL", "Liga dos Campeões", "EUR", 0, None, "soccer_uefa_champs_league", "🇪🇺"),
    Competition("UEL", "Liga Europa", "EUR", 0, None, "soccer_uefa_europa_league", "🇪🇺"),
    Competition("UECL", "Liga Conferência", "EUR", 0, None, "soccer_uefa_europa_conference_league", "🇪🇺"),
]

COMP_BY_KEY = {c.key: c for c in COMPETITIONS}
COMP_BY_FD = {c.fd_code: c for c in COMPETITIONS if c.fd_code}
COMP_BY_ODDS = {c.odds_key: c for c in COMPETITIONS}
DOMESTIC = [c for c in COMPETITIONS if c.tier > 0]
CUPS = [c for c in COMPETITIONS if c.tier == 0]

# ---------------------------------------------------------------- modelo
DECAY_HALF_LIFE_DAYS = 300        # peso de um jogo cai para metade a cada ~10 meses
RATINGS_WINDOW_DAYS = 3 * 365     # janela de jogos usada para ajustar ataque/defesa
MAX_GOALS = 10                    # matriz de resultados 0..10

# ---------------------------------------------------------------- apostas
# "Valor" = odd da casa portuguesa acima do preço justo da Pinnacle (sem margem).
# A Pinnacle é usada só como referência de preço. Vantagens mínimas validadas no backtest:
MIN_EDGE = {"1x2": 0.03, "dc": 0.03, "ou": 0.02, "ah": 0.02}
SAFE_MIN_PROB = 0.70              # "mais prováveis"
# Intervalo de odds das apostas de valor. Odds altas (azarões, empates) só acrescentavam ruído: no backtest
# 2018–26, todas as odds = +1.2% ± 2.1%; só 1.40–3.20 = +5.6% ± 1.8%.
VALUE_ODDS_MIN = 1.40
VALUE_ODDS_MAX = 3.20

# ---------------------------------------------------------------- analista IA (grátis: Gemini / Groq)
# Todos os jogos têm leitura até 48 h antes (lida na véspera e atualizada no dia do jogo). Jogos com aposta de
# valor usam o modelo mais forte (1 jogo por pedido); os outros vão em grupos para o modelo leve, que tem mais
# pedidos grátis por dia. Quando a IA não chega, a leitura é escrita a partir das estatísticas.
ANALYST_WINDOW_HOURS = 48         # leitura dos jogos que começam nas próximas 48 h
ANALYST_REFRESH_HOURS = 20        # refaz a leitura de um jogo ao fim de 20 h (notícias novas)
ANALYST_MAX_BETS = 12             # jogos com aposta analisados pelo modelo forte por execução
ANALYST_MAX_READS = 150           # jogos sem aposta lidos pelo modelo leve por execução
ANALYST_BATCH = 5                 # jogos por pedido no modelo leve
HIGHLIGHTS_MIN, HIGHLIGHTS_MAX = 3, 5   # destaques do dia
KELLY_FRACTION = 0.25
KELLY_CAP = 0.03                  # máximo 3% da banca por aposta
SHARP_BOOK = "pinnacle"
# casas do utilizador (Portugal) e as versões internacionais disponíveis no The Odds API
USER_BOOKS = ["Betano", "Betclic", "Bwin", "888sport"]
PROXY_BOOKS = {"betclic_fr": "Betclic (FR)", "sport888": "888sport"}
# bolsas de apostas: nunca usadas (não existem em Portugal)
EXCLUDED_BOOKMAKERS = {"betfair_ex_eu", "betfair_ex_uk", "betfair_ex_au", "matchbook", "smarkets", "betfair_sb_uk"}

# ---------------------------------------------------------------- The Odds API (plano gratuito: 500 créditos/mês)
ODDS_REGIONS = "eu"
ODDS_MARKETS = "h2h,spreads,totals"
ODDS_MONTHLY_BUDGET = 480         # margem de segurança de 20 créditos
ODDS_WINDOW_HOURS = 48            # só pede odds para competições com jogos nas próximas 48 h
ODDS_MIN_REFRESH_HOURS = 20       # não volta a pedir a mesma competição antes de 20 h
EVENTS_DAYS_AHEAD = 7             # jogos mostrados no site
