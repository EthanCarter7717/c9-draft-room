#!/usr/bin/env python3
"""Build the compact runtime dataset (data/games.json.gz) from the GPTilt parquet snapshots.

Source: https://huggingface.co/datasets/gptilt/lol-esports-matches (CC BY-SA 3.0, derived from Leaguepedia).
Keeps games since --since (default 2025-01-01) and writes plain JSON so the app itself needs no
third-party packages at runtime.

Usage:  uvx --with pandas --with pyarrow python scripts/prepare_data.py
"""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def to_list(v):
    if v is None:
        return []
    try:
        return [str(x) for x in list(v) if x is not None and str(x).strip()]
    except TypeError:
        return []


def main() -> None:
    import pandas as pd

    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2025-01-01")
    ap.add_argument("--out", default=str(ROOT / "data" / "games.json.gz"))
    args = ap.parse_args()

    games = pd.read_parquet(ROOT / "data" / "games.parquet")
    matches = pd.read_parquet(ROOT / "data" / "matches.parquet")
    tourn = pd.read_parquet(ROOT / "data" / "tournaments.parquet")

    games["dt"] = pd.to_datetime(games["datetime_utc"], errors="coerce")
    games = games[games["dt"] >= pd.Timestamp(args.since)].copy()
    m = matches.set_index("match_id")
    t = tourn.set_index("tournament_id")

    out = []
    for r in games.itertuples(index=False):
        pb, pr = to_list(r.picks_blue), to_list(r.picks_red)
        if len(pb) != 5 or len(pr) != 5 or not r.team_blue or not r.team_red:
            continue
        best_of = None
        if r.match_id in m.index:
            bo = m.loc[r.match_id, "best_of"]
            bo = bo.iloc[0] if hasattr(bo, "iloc") else bo
            best_of = int(bo) if pd.notna(bo) else None
        league = region = None
        if r.tournament in t.index:
            row = t.loc[r.tournament]
            row = row.iloc[0] if isinstance(row, pd.DataFrame) else row
            league, region = row.get("league"), row.get("region")
        out.append({
            "game_id": r.game_id,
            "match_id": r.match_id,
            "tournament": r.tournament,
            "league": None if league is None or pd.isna(league) else str(league),
            "region": None if region is None or pd.isna(region) else str(region),
            "game_number": int(r.game_number) if pd.notna(r.game_number) else 1,
            "best_of": best_of,
            "date": r.dt.strftime("%Y-%m-%d"),
            "patch": None if r.patch is None or pd.isna(r.patch) else str(r.patch),
            "blue": r.team_blue,
            "red": r.team_red,
            "winner": r.winner if isinstance(r.winner, str) else None,
            "picks_blue": pb,
            "picks_red": pr,
            "bans_blue": to_list(r.bans_blue),
            "bans_red": to_list(r.bans_red),
        })
    out.sort(key=lambda g: (g["date"], g["match_id"] or "", g["game_number"]))
    payload = {
        "source": "GPTilt lol-esports-matches (Leaguepedia), CC BY-SA 3.0",
        "since": args.since,
        "games": out,
    }
    with gzip.open(args.out, "wt", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {len(out)} games to {args.out}")


if __name__ == "__main__":
    main()
