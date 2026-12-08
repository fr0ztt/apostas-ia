"""Correspondência de nomes de equipas entre fontes (The Odds API, ClubElo, openfootball → football-data)."""
from __future__ import annotations

import difflib
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

ALIASES_FILE = Path(__file__).with_name("aliases.json")

# abreviaturas usadas pelo football-data → forma longa (para comparar)
FD_EXPAND = {
    "man city": "manchester city", "man united": "manchester united", "nott m forest": "nottingham forest",
    "sheffield weds": "sheffield wednesday", "sheffield united": "sheffield united", "qpr": "queens park rangers",
    "west brom": "west bromwich albion", "wolves": "wolverhampton wanderers", "spurs": "tottenham",
    "sp lisbon": "sporting lisbon", "sp braga": "braga", "guimaraes": "vitoria guimaraes",
    "ath madrid": "atletico madrid", "ath bilbao": "athletic bilbao", "sociedad": "real sociedad",
    "betis": "real betis", "celta": "celta vigo", "espanol": "espanyol", "vallecano": "rayo vallecano",
    "la coruna": "deportivo la coruna", "sp gijon": "sporting gijon", "huesca": "sd huesca",
    "m gladbach": "borussia monchengladbach", "ein frankfurt": "eintracht frankfurt", "fc koln": "fc koln cologne",
    "dortmund": "borussia dortmund", "leverkusen": "bayer leverkusen", "bayern munich": "bayern munich",
    "hertha": "hertha berlin", "st pauli": "st pauli", "greuther furth": "greuther furth", "fortuna dusseldorf": "fortuna dusseldorf",
    "paris sg": "paris saint germain", "st etienne": "saint etienne", "inter": "inter milan", "milan": "ac milan",
    "verona": "hellas verona", "spal": "spal", "roma": "as roma", "lens": "rc lens",
    "newcastle": "newcastle united", "estrela": "cf estrela amadora", "academico viseu": "academico de viseu", "maritimo": "cs maritimo",
}
STOP = {"fc", "cf", "afc", "sc", "ac", "as", "ss", "ssc", "us", "cd", "ud", "sd", "rc", "rcd", "ca", "club", "de", "la",
        "the", "calcio", "sv", "vfb", "vfl", "tsg", "fsv", "bv", "bsc", "1", "04", "05", "1899", "1846", "1860", "fk",
        "sk", "fsc", "sl", "sad", "clube", "futebol", "football", "and", "cfc", "osc", "ogc", "aj", "hsc"}


def _strip_accents(s: str) -> str:
    s = s.replace("ø", "o").replace("Ø", "O").replace("ß", "ss").replace("ł", "l")
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm(s: str) -> str:
    s = _strip_accents(s).lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str) -> set[str]:
    return {t for t in norm(s).split() if t not in STOP}


@lru_cache(maxsize=1)
def manual_aliases() -> dict[str, str]:
    if ALIASES_FILE.exists():
        return json.loads(ALIASES_FILE.read_text(encoding="utf-8"))
    return {}


def _expanded(fd_name: str) -> str:
    n = norm(fd_name)
    return FD_EXPAND.get(n, n)


def similarity(a: str, b_fd: str) -> float:
    na, nb = norm(a), _expanded(b_fd)
    if na == nb:
        return 1.0
    ta, tb = tokens(na), tokens(nb)
    jacc = len(ta & tb) / max(len(ta | tb), 1)
    seq = difflib.SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio()
    contain = 1.0 if (ta and tb and (ta <= tb or tb <= ta)) else 0.0
    return max(seq, 0.5 * jacc + 0.5 * contain, jacc)


def _is_reserve(n: str) -> bool:
    t = norm(n).split()
    return bool(t) and t[-1] in {"b", "ii", "2", "u23", "u21"}


def match(name: str, candidates: list[str], threshold: float = 0.62) -> str | None:
    """Melhor correspondência de `name` (fonte externa) entre nomes do football-data."""
    alias = manual_aliases().get(name)
    if alias is not None:
        return alias if alias in candidates else None
    if name in candidates:
        return name
    reserve = _is_reserve(name)
    pool = [c for c in candidates if _is_reserve(c) == reserve]  # equipa B só corresponde a equipa B
    scored = sorted(((similarity(name, c), c) for c in pool), reverse=True)
    if not scored or scored[0][0] < threshold:
        return None
    # ambiguidade: dois candidatos quase iguais → não arriscar
    if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.04 and scored[0][0] < 0.95:
        return None
    return scored[0][1]


def match_strict(name: str, candidates: list[str]) -> str | None:
    """Para taças: só aceita correspondências quase certas (evita ligar clubes estrangeiros a clubes nossos)."""
    alias = manual_aliases().get(name)
    if alias is not None and alias in candidates:
        return alias
    if name in candidates:
        return name
    scored = sorted(((similarity(name, c), c) for c in candidates), reverse=True)
    if scored and scored[0][0] >= 0.9 and (len(scored) == 1 or scored[1][0] < 0.9):
        return scored[0][1]
    return None


class TeamMap:
    """Mapa persistente nome externo → nome football-data (data/state/team_map.json).

    - ligas nacionais: correspondência dentro das equipas do país (football-data, épocas recentes)
    - taças: o nome tem de corresponder (de forma estrita) a um nome visto nas ligas nacionais do
      The Odds API; clubes de outros países ficam sem rating do nosso modelo (só ClubElo)."""

    def __init__(self, path: Path, fd_by_country: dict[str, list[str]]):
        self.path = path
        self.fd_by_country = fd_by_country
        self.map: dict[str, str] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        self.unmatched: set[str] = set()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(dict(sorted(self.map.items())), ensure_ascii=False, indent=1), encoding="utf-8")

    def domestic(self, name: str, country: str) -> str | None:
        key = f"{country}|{name}"
        cands = self.fd_by_country.get(country, [])
        if key in self.map and self.map[key] in cands:
            return self.map[key]
        fd = match(name, cands)
        if fd:
            self.map[key] = fd
        else:
            self.unmatched.add(key)
        return fd

    def cup(self, name: str) -> tuple[str | None, str | None]:
        """Devolve (nome football-data, país) ou (None, None)."""
        known = {k.split("|", 1)[1]: (v, k.split("|", 1)[0]) for k, v in self.map.items() if "|" in k}
        hit = match_strict(name, list(known))
        if hit:
            return known[hit]
        # segunda tentativa: nomes do football-data de todos os países (também só correspondências quase certas)
        fd_all = {fd: cc for cc, names in self.fd_by_country.items() for fd in names}
        hit = match_strict(name, list(fd_all))
        if hit:
            return hit, fd_all[hit]
        return None, None
