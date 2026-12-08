"""Features pré-jogo para o combinador LightGBM (só usam informação anterior ao jogo)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .models.elo import HFA, expected, run_elo

EWM_SPAN = 8
TEAM_STATS = {  # estatística (do ponto de vista da equipa) -> (coluna casa, coluna fora)
    "gf": ("fthg", "ftag"), "ga": ("ftag", "fthg"),
    "sf": ("hs", "as_"), "sa": ("as_", "hs"),
    "sotf": ("hst", "ast"), "sota": ("ast", "hst"),
    "cf": ("hc", "ac"), "ca": ("ac", "hc"),
    "pts": (None, None),
}


def _long_format(df: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por equipa por jogo."""
    parts = []
    for side, opp in (("home", "away"), ("away", "home")):
        d = pd.DataFrame({"match_id": df["match_id"], "date": df["date"], "team": df[side], "is_home": side == "home"})
        for stat, (hcol, acol) in TEAM_STATS.items():
            if stat == "pts":
                gf = df["fthg"] if side == "home" else df["ftag"]
                ga = df["ftag"] if side == "home" else df["fthg"]
                d[stat] = np.where(gf > ga, 3.0, np.where(gf == ga, 1.0, 0.0))
                d.loc[gf.isna(), stat] = np.nan
            else:
                d[stat] = df[hcol] if side == "home" else df[acol]
        parts.append(d)
    return pd.concat(parts, ignore_index=True).sort_values(["team", "date"])


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """df: jogos passados + futuros (golos NaN nos futuros). Devolve features por match_id."""
    df = df.sort_values("date").reset_index(drop=True)
    tiers = {c.key: c.tier for c in config.DOMESTIC}

    elo, _ = run_elo(df, tiers)
    feats = pd.DataFrame({"match_id": df["match_id"]})
    feats["elo_h"], feats["elo_a"] = elo["elo_h"].to_numpy(), elo["elo_a"].to_numpy()
    feats["elo_diff"] = feats["elo_h"] - feats["elo_a"]
    feats["elo_exp"] = expected(feats["elo_diff"] + HFA)

    long = _long_format(df)
    stats = [s for s in TEAM_STATS]
    g = long.groupby("team", sort=False)
    # médias móveis exponenciais ANTES do jogo (shift 1)
    for s in stats:
        long[f"{s}_ewm"] = g[s].transform(lambda x: x.shift(1).ewm(span=EWM_SPAN, min_periods=1, ignore_na=True).mean())
    long["rest"] = g["date"].diff().dt.total_seconds() / 86400.0
    long["rest"] = long["rest"].clip(upper=21)
    # forma específica casa/fora (pontos)
    long["pts_venue_ewm"] = long.groupby(["team", "is_home"], sort=False)["pts"].transform(
        lambda x: x.shift(1).ewm(span=6, min_periods=1, ignore_na=True).mean())

    cols = [f"{s}_ewm" for s in stats] + ["rest", "pts_venue_ewm"]
    home = long[long["is_home"]].set_index("match_id")[cols].add_prefix("h_")
    away = long[~long["is_home"]].set_index("match_id")[cols].add_prefix("a_")
    feats = feats.join(home, on="match_id").join(away, on="match_id")

    for s in ("gf", "ga", "sf", "sotf", "sota", "cf", "pts"):
        feats[f"d_{s}"] = feats[f"h_{s}_ewm"] - feats[f"a_{s}_ewm"]
    feats["tier"] = df["comp"].map(tiers).to_numpy()
    comp_index = {c.key: i for i, c in enumerate(config.DOMESTIC)}
    feats["comp_code"] = df["comp"].map(comp_index).to_numpy()
    return feats
