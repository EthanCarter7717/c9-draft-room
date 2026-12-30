"""Draft scouting engine for Cloud9 LoL draft preparation.

Pure standard library. Loads the compact dataset produced by scripts/prepare_data.py and provides:

* team listing / search
* opponent draft-tendency scouting (picks, bans, presence, role pools, side splits)
* Fearless Draft series analysis (how pools and tendencies shift in games 2-5)
* head-to-head draft history against Cloud9
* a Fearless-aware draft board with ban/pick recommendations and a live win-probability estimate
* role-aware pick / counter-pick recommendations for the roles each side still has open
* a trained, chronologically validated win-probability model (see scripts/train_model.py)
* a printable pre-match scouting dossier
* data-backed "how to win" insights, each with its sample size
"""
from __future__ import annotations

import gzip
import itertools
import json
import math
import os
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .model import WinModel
from .profiles import composition
from .roles import RoleModel

ROLES = ["Top", "Jungle", "Mid", "Bot", "Support"]
DEFAULT_TEAM = "Cloud9"
DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "games.json.gz"

# Standard tournament draft order (20 actions). B = blue side, R = red side.
DRAFT_ORDER = [
    ("B", "ban"), ("R", "ban"), ("B", "ban"), ("R", "ban"), ("B", "ban"), ("R", "ban"),
    ("B", "pick"), ("R", "pick"), ("R", "pick"), ("B", "pick"), ("B", "pick"), ("R", "pick"),
    ("R", "ban"), ("B", "ban"), ("R", "ban"), ("B", "ban"),
    ("R", "pick"), ("B", "pick"), ("B", "pick"), ("R", "pick"),
]


def _rate(n: int, d: int) -> float:
    return round(n / d, 4) if d else 0.0


def smoothed_wr(wins: float, games: int, prior: float = 0.5, strength: float = 4.0) -> float:
    """Win rate shrunk toward a prior so tiny samples do not dominate recommendations."""
    return (wins + prior * strength) / (games + strength)


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


@dataclass
class Game:
    game_id: str
    match_id: str
    tournament: str
    league: str | None
    game_number: int
    best_of: int | None
    date: str
    patch: str | None
    blue: str
    red: str
    winner: str | None
    picks: dict = field(default_factory=dict)  # team -> [5 champs role ordered]
    bans: dict = field(default_factory=dict)   # team -> [champs]
    side: dict = field(default_factory=dict)   # team -> "blue"/"red"
    region: str | None = None

    def opponent_of(self, team: str) -> str:
        return self.red if team == self.blue else self.blue

    def has(self, team: str) -> bool:
        return team == self.blue or team == self.red

    def won(self, team: str) -> bool | None:
        if self.winner is None:
            return None
        return self.winner == team


class DraftScout:
    def __init__(self, path: str | os.PathLike | None = None):
        path = Path(path or os.environ.get("DRAFTSCOUT_DATA", DATA_PATH))
        with gzip.open(path, "rt", encoding="utf-8") as f:
            payload = json.load(f)
        self.source = payload.get("source", "")
        self.games: list[Game] = []
        self.by_team: dict[str, list[Game]] = defaultdict(list)
        self.by_match: dict[str, list[Game]] = defaultdict(list)
        for g in payload["games"]:
            game = Game(
                game_id=g["game_id"], match_id=g["match_id"], tournament=g["tournament"],
                league=g.get("league"), region=g.get("region"), game_number=g["game_number"], best_of=g.get("best_of"),
                date=g["date"], patch=g.get("patch"), blue=g["blue"], red=g["red"], winner=g.get("winner"),
                picks={g["blue"]: g["picks_blue"], g["red"]: g["picks_red"]},
                bans={g["blue"]: g["bans_blue"], g["red"]: g["bans_red"]},
                side={g["blue"]: "blue", g["red"]: "red"},
            )
            self.games.append(game)
            self.by_team[game.blue].append(game)
            self.by_team[game.red].append(game)
            self.by_match[game.match_id].append(game)
        for series in self.by_match.values():
            series.sort(key=lambda x: x.game_number)
        self.date_min = min(g.date for g in self.games)
        self.date_max = max(g.date for g in self.games)
        self._global_champ_cache: dict[tuple, dict] = {}
        self.roles = RoleModel(self.games)
        self._model: WinModel | None = None
        self._pair_cache: dict | None = None

    @property
    def model(self) -> WinModel:
        if self._model is None:
            self._model = WinModel(self.games)
        return self._model

    # ------------------------------------------------------------------ helpers
    def meta(self) -> dict:
        leagues = Counter(g.league for g in self.games if g.league)
        return {
            "source": self.source,
            "games": len(self.games),
            "series": len(self.by_match),
            "teams": len(self.by_team),
            "date_min": self.date_min,
            "date_max": self.date_max,
            "default_team": DEFAULT_TEAM,
            "top_leagues": leagues.most_common(12),
        }

    def teams(self, query: str = "", limit: int = 40, since: str | None = None) -> list[dict]:
        q = query.strip().lower()
        rows = []
        for team, games in self.by_team.items():
            if q and q not in team.lower():
                continue
            gs = [g for g in games if not since or g.date >= since]
            if not gs:
                continue
            rows.append({"team": team, "games": len(gs), "last_played": max(g.date for g in gs)})
        rows.sort(key=lambda r: (-r["games"], r["team"]))
        return rows[:limit]

    def resolve_team(self, name: str) -> str | None:
        if name in self.by_team:
            return name
        low = name.strip().lower()
        for t in self.by_team:
            if t.lower() == low:
                return t
        cands = [t for t in self.by_team if low and low in t.lower()]
        cands.sort(key=lambda t: -len(self.by_team[t]))
        return cands[0] if cands else None

    def team_games(self, team: str, since: str | None = None, until: str | None = None,
                   league: str | None = None, patches: int | None = None) -> list[Game]:
        gs = self.by_team.get(team, [])
        out = [g for g in gs if (not since or g.date >= since) and (not until or g.date <= until)
               and (not league or g.league == league)]
        if patches:
            recent = self.recent_patches(patches)
            out = [g for g in out if g.patch in recent]
        return out

    def recent_patches(self, n: int) -> set[str]:
        seen: list[str] = []
        for g in reversed(self.games):
            if g.patch and g.patch not in seen:
                seen.append(g.patch)
            if len(seen) >= n:
                break
        return set(seen)

    # ------------------------------------------------------------------ global champion stats
    def global_champ_stats(self, since: str | None = None) -> dict:
        key = (since,)
        if key in self._global_champ_cache:
            return self._global_champ_cache[key]
        picks = Counter()
        wins = Counter()
        bans = Counter()
        total = 0
        for g in self.games:
            if since and g.date < since:
                continue
            total += 1
            for team in (g.blue, g.red):
                for c in g.picks[team]:
                    picks[c] += 1
                    if g.won(team):
                        wins[c] += 1
                for c in set(g.bans[team]):
                    bans[c] += 1
        stats = {"total_games": total, "picks": picks, "wins": wins, "bans": bans}
        self._global_champ_cache[key] = stats
        return stats

    # ------------------------------------------------------------------ scouting
    def scout(self, team: str, since: str | None = None, league: str | None = None,
              patches: int | None = None) -> dict:
        team = self.resolve_team(team) or team
        gs = self.team_games(team, since=since, league=league, patches=patches)
        n = len(gs)
        wins = sum(1 for g in gs if g.won(team))
        decided = sum(1 for g in gs if g.won(team) is not None)

        champ_pick = Counter()
        champ_pick_w = Counter()
        champ_roles: dict[str, Counter] = defaultdict(Counter)
        opp_ban = Counter()       # banned by the opponent (targeted at this team)
        own_ban = Counter()       # banned by this team
        presence = Counter()
        side_stats = {"blue": [0, 0], "red": [0, 0]}
        by_gn: dict[str, Counter] = {"1": Counter(), "2": Counter(), "3+": Counter()}
        gn_counts = Counter()
        opponents = Counter()
        
        for g in gs:
            opp = g.opponent_of(team)
            opponents[opp] += 1
            side = g.side[team]
            side_stats[side][1] += 1
            if g.won(team):
                side_stats[side][0] += 1
            bucket = "1" if g.game_number == 1 else ("2" if g.game_number == 2 else "3+")
            gn_counts[bucket] += 1
            for i, c in enumerate(g.picks[team]):
                champ_pick[c] += 1
                champ_roles[c][ROLES[i]] += 1
                by_gn[bucket][c] += 1
                if g.won(team):
                    champ_pick_w[c] += 1
            for c in set(g.bans[opp]):
                opp_ban[c] += 1
            for c in set(g.bans[team]):
                own_ban[c] += 1
            for c in set(g.picks[team]) | set(g.bans[team]) | set(g.bans[opp]):
                presence[c] += 1

        def champ_rows(counter: Counter, denom: int, with_wr: bool = False) -> list[dict]:
            rows = []
            for c, k in counter.most_common():
                row = {"champion": c, "count": k, "rate": _rate(k, denom)}
                if with_wr:
                    w = champ_pick_w[c]
                    row["wins"] = w
                    row["win_rate"] = _rate(w, k)
                    roles = champ_roles[c]
                    row["role"] = roles.most_common(1)[0][0] if roles else None
                rows.append(row)
            return rows

        role_pools = {r: [] for r in ROLES}
        for c, roles in champ_roles.items():
            for r, k in roles.items():
                role_pools[r].append({"champion": c, "count": k})
        for r in ROLES:
            role_pools[r].sort(key=lambda x: -x["count"])
            role_pools[r] = role_pools[r][:8]

        # first rotation: champions taken in the first pick phase by this team (approx: picks that
        # are also among their most contested). We expose blue-side first picks instead.
        blue_first = Counter()
        for g in gs:
            if g.side[team] == "blue":
                blue_first.update(set(g.picks[team]))
        blue_games = side_stats["blue"][1]

        fearless = self.fearless_profile(team, gs)
        return {
            "team": team,
            "filters": {"since": since, "league": league, "patches": patches},
            "games": n,
            "series": len({g.match_id for g in gs}),
            "wins": wins,
            "win_rate": _rate(wins, decided),
            "date_range": [min((g.date for g in gs), default=None), max((g.date for g in gs), default=None)],
            "sides": {s: {"wins": v[0], "games": v[1], "win_rate": _rate(v[0], v[1])} for s, v in side_stats.items()},
            "picks": champ_rows(champ_pick, n, with_wr=True)[:25],
            "targeted_bans": champ_rows(opp_ban, n)[:15],
            "own_bans": champ_rows(own_ban, n)[:15],
            "presence": champ_rows(presence, n)[:25],
            "role_pools": role_pools,
            "blue_side_picks": [{"champion": c, "count": k, "rate": _rate(k, blue_games)} for c, k in blue_first.most_common(8)],
            "picks_by_game_number": {
                b: {"games": gn_counts[b], "top": [{"champion": c, "count": k, "rate": _rate(k, gn_counts[b])}
                                                   for c, k in cnt.most_common(8)]}
                for b, cnt in by_gn.items()
            },
            "opponents": [{"team": t, "games": k} for t, k in opponents.most_common(12)],
            "fearless": fearless,
            "recent_series": self.recent_series(team, gs, limit=8),
        }

    def fearless_profile(self, team: str, gs: list[Game]) -> dict:
        """How the team's champion pool behaves as a Fearless series goes deeper."""
        match_ids = {g.match_id for g in gs}
        buckets = {"1": {"games": 0, "fresh": 0, "picks": 0, "wins": 0, "decided": 0},
                   "2": {"games": 0, "fresh": 0, "picks": 0, "wins": 0, "decided": 0},
                   "3+": {"games": 0, "fresh": 0, "picks": 0, "wins": 0, "decided": 0}}
        later_picks = Counter()
        repeat_violations = 0
        later_games_checked = 0
        for mid in match_ids:
            series = self.by_match[mid]
            used: set[str] = set()
            for g in series:
                if g.has(team):
                    b = "1" if g.game_number == 1 else ("2" if g.game_number == 2 else "3+")
                    buckets[b]["games"] += 1
                    buckets[b]["picks"] += len(g.picks[team])
                    fresh = [c for c in g.picks[team] if c not in used]
                    buckets[b]["fresh"] += len(fresh)
                    if g.won(team) is not None:
                        buckets[b]["decided"] += 1
                        buckets[b]["wins"] += int(bool(g.won(team)))
                    if g.game_number > 1:
                        later_games_checked += 1
                        if len(fresh) < len(g.picks[team]):
                            repeat_violations += 1
                        for c in g.picks[team]:
                            later_picks[c] += 1
                used |= set(g.picks[g.blue]) | set(g.picks[g.red])
        out = {}
        for b, v in buckets.items():
            out[b] = {
                "games": v["games"],
                "win_rate": _rate(v["wins"], v["decided"]),
                "fresh_pick_share": _rate(v["fresh"], v["picks"]),
            }
        out["later_game_top_picks"] = [{"champion": c, "count": k} for c, k in later_picks.most_common(10)]
        out["later_games_checked"] = later_games_checked
        out["later_games_with_repeat_pick"] = repeat_violations
        return out

    def recent_series(self, team: str, gs: list[Game], limit: int = 8) -> list[dict]:
        mids = []
        for g in sorted(gs, key=lambda x: x.date, reverse=True):
            if g.match_id not in mids:
                mids.append(g.match_id)
            if len(mids) >= limit:
                break
        res = []
        for mid in mids:
            series = self.by_match[mid]
            opp = series[0].opponent_of(team) if series[0].has(team) else None
            res.append({
                "match_id": mid,
                "date": series[0].date,
                "tournament": series[0].tournament,
                "opponent": opp,
                "best_of": series[0].best_of,
                "score": f"{sum(1 for g in series if g.won(team))}-{sum(1 for g in series if g.won(team) is False)}",
                "games": [{
                    "game_number": g.game_number,
                    "side": g.side.get(team),
                    "won": g.won(team),
                    "patch": g.patch,
                    "picks": g.picks.get(team, []),
                    "opp_picks": g.picks.get(opp, []) if opp else [],
                    "bans": g.bans.get(team, []),
                    "opp_bans": g.bans.get(opp, []) if opp else [],
                } for g in series],
            })
        return res

    def head_to_head(self, team: str, opponent: str, since: str | None = None) -> dict:
        team = self.resolve_team(team) or team
        opponent = self.resolve_team(opponent) or opponent
        gs = [g for g in self.team_games(team, since=since) if g.opponent_of(team) == opponent]
        wins = sum(1 for g in gs if g.won(team))
        opp_picks = Counter()
        our_bans_vs = Counter()
        for g in gs:
            opp_picks.update(g.picks[opponent])
            our_bans_vs.update(set(g.bans[team]))
        return {
            "team": team, "opponent": opponent, "games": len(gs), "wins": wins,
            "series": self.recent_series(team, gs, limit=10),
            "opponent_picks": [{"champion": c, "count": k} for c, k in opp_picks.most_common(10)],
            "our_bans": [{"champion": c, "count": k} for c, k in our_bans_vs.most_common(10)],
        }

    # ------------------------------------------------------------------ draft board
    def draft_state(self, opponent: str, our_side: str = "blue", game_number: int = 1,
                    previous_games: list[dict] | None = None, actions: list[dict] | None = None,
                    our_team: str = DEFAULT_TEAM, since: str | None = None,
                    fearless: bool = True) -> dict:
        """Evaluate a live draft.

        previous_games: [{"our": [champs], "opp": [champs]}] picks from earlier games of this series.
        actions: chronological list of {"champion": str} in standard draft order; side/type inferred.
        """
        opponent = self.resolve_team(opponent) or opponent
        our_team = self.resolve_team(our_team) or our_team
        our_side = "red" if str(our_side).lower().startswith("r") else "blue"
        actions = actions or []
        previous_games = previous_games or []

        locked: set[str] = set()
        if fearless:
            for pg in previous_games:
                locked |= set(pg.get("our", [])) | set(pg.get("opp", []))

        our_picks, opp_picks, our_bans, opp_bans = [], [], [], []
        timeline = []
        for i, a in enumerate(actions[: len(DRAFT_ORDER)]):
            side, kind = DRAFT_ORDER[i]
            champ = a.get("champion") if isinstance(a, dict) else str(a)
            if not champ:
                continue
            ours = (side == "B") == (our_side == "blue")
            if kind == "pick":
                (our_picks if ours else opp_picks).append(champ)
            else:
                (our_bans if ours else opp_bans).append(champ)
            timeline.append({"n": i + 1, "side": side, "type": kind, "team": our_team if ours else opponent,
                             "champion": champ})
        unavailable = locked | set(our_picks) | set(opp_picks) | set(our_bans) | set(opp_bans)

        step = len(timeline)
        if step < len(DRAFT_ORDER):
            side, kind = DRAFT_ORDER[step]
            on_clock = {"n": step + 1, "side": side, "type": kind,
                        "team": our_team if ((side == "B") == (our_side == "blue")) else opponent,
                        "ours": (side == "B") == (our_side == "blue")}
        else:
            on_clock = None

        opp_prof = self._team_champ_profile(opponent, since)
        our_prof = self._team_champ_profile(our_team, since)
        glob = self.global_champ_stats(since)
        pool = set(glob["picks"]) | set(glob["bans"])

        winprob = self.win_probability(our_team, opponent, our_picks, opp_picks, our_side, since)

        bans, picks, denies = [], [], []
        for c in pool:
            if c in unavailable:
                continue
            o = opp_prof.get(c, {})
            u = our_prof.get(c, {})
            g_games = glob["picks"][c]
            g_wr = smoothed_wr(glob["wins"][c], g_games)
            o_pick = o.get("pick_rate", 0.0)
            o_wr = smoothed_wr(o.get("pick_wins", 0), o.get("picks", 0), prior=g_wr)
            u_pick = u.get("pick_rate", 0.0)
            u_wr = smoothed_wr(u.get("pick_wins", 0), u.get("picks", 0), prior=g_wr)
            threat = o_pick * (0.5 + o_wr) + 0.35 * o.get("targeted_ban_rate", 0.0) + 0.15 * max(g_wr - 0.5, 0)
            bans.append({
                "champion": c, "score": round(threat, 4),
                "opp_picks": o.get("picks", 0), "opp_pick_rate": round(o_pick, 4),
                "opp_win_rate": _rate(o.get("pick_wins", 0), o.get("picks", 0)),
                "opp_games": o.get("team_games", 0),
                "targeted_ban_rate": round(o.get("targeted_ban_rate", 0.0), 4),
                "global_presence": _rate(g_games + glob["bans"][c], max(glob["total_games"], 1)),
                "reason": self._ban_reason(c, o, opponent),
            })
            value = (0.45 * u_pick + 0.25 * max(u_wr - 0.45, 0) + 0.2 * _rate(g_games + glob["bans"][c], max(glob["total_games"], 1))
                     + 0.1 * o.get("own_ban_rate", 0.0))
            if len(our_picks) < 5:
                picks.append({
                    "champion": c, "score": round(value, 4),
                    "our_picks": u.get("picks", 0), "our_pick_rate": round(u_pick, 4),
                    "our_win_rate": _rate(u.get("pick_wins", 0), u.get("picks", 0)),
                    "global_win_rate": _rate(glob["wins"][c], g_games),
                    "role": u.get("role") or self._global_role(c),
                })
        bans.sort(key=lambda r: -r["score"])
        picks.sort(key=lambda r: -r["score"])

        result = {
            "our_team": our_team, "opponent": opponent, "our_side": our_side,
            "game_number": game_number, "fearless": fearless,
            "fearless_locked": sorted(locked),
            "our_picks": our_picks, "opp_picks": opp_picks, "our_bans": our_bans, "opp_bans": opp_bans,
            "timeline": timeline, "on_clock": on_clock,
            "win_probability": winprob,
            "ban_recommendations": [b for b in bans if b["score"] > 0][:8],
            "pick_recommendations": picks[:8],
            "available_champions": sorted(pool - unavailable),
        }
        roles = self.role_state(our_picks, opp_picks)
        result["roles"] = roles
        result["role_recommendations"] = self.role_aware_picks(
            our_team, our_picks, opp_picks, unavailable, pool, since=since)
        result["opponent_role_recommendations"] = self.role_aware_picks(
            opponent, opp_picks, our_picks, unavailable, pool, since=since, limit=6)
        result.update(self.draft_intelligence(
            our_team, opponent, our_side, timeline, our_picks, opp_picks, unavailable, pool, on_clock,
            previous_games, fearless, since))
        self.annotate_model_deltas(result, our_team, opponent, our_side)
        # Backwards-compatible flat list: role-aware ranking for our remaining open roles.
        if result["role_recommendations"]["recommendations"]:
            result["pick_recommendations"] = result["role_recommendations"]["recommendations"][:8]
        return result

    @staticmethod
    def _ban_reason(c: str, o: dict, opponent: str) -> str:
        if not o or not o.get("picks"):
            if o and o.get("targeted_ban_rate", 0) > 0.15:
                return f"Other teams often ban {c} against {opponent} ({o.get('targeted_bans', 0)}/{o.get('team_games', 0)} games)"
            return "Meta priority; not picked by this opponent in the sample"
        return (f"{opponent} picked {c} in {o['picks']}/{o.get('team_games', 0)} games "
                f"({o.get('pick_wins', 0)} wins)")

    _role_cache: dict | None = None

    def _global_role(self, champ: str) -> str | None:
        if self._role_cache is None:
            rc: dict[str, Counter] = defaultdict(Counter)
            for g in self.games:
                for team in (g.blue, g.red):
                    for i, c in enumerate(g.picks[team]):
                        rc[c][ROLES[i]] += 1
            self._role_cache = {c: v.most_common(1)[0][0] for c, v in rc.items()}
        return self._role_cache.get(champ)

    _prof_cache: dict = {}

    def _team_champ_profile(self, team: str, since: str | None) -> dict:
        key = (team, since)
        if key in self._prof_cache:
            return self._prof_cache[key]
        gs = self.team_games(team, since=since)
        n = len(gs)
        prof: dict[str, dict] = defaultdict(lambda: {"picks": 0, "pick_wins": 0, "targeted_bans": 0, "own_bans": 0,
                                                     "roles": Counter()})
        for g in gs:
            opp = g.opponent_of(team)
            for i, c in enumerate(g.picks[team]):
                prof[c]["picks"] += 1
                prof[c]["roles"][ROLES[i]] += 1
                if g.won(team):
                    prof[c]["pick_wins"] += 1
            for c in set(g.bans[opp]):
                prof[c]["targeted_bans"] += 1
            for c in set(g.bans[team]):
                prof[c]["own_bans"] += 1
        out = {}
        for c, v in prof.items():
            out[c] = {
                "picks": v["picks"], "pick_wins": v["pick_wins"], "targeted_bans": v["targeted_bans"],
                "team_games": n,
                "pick_rate": v["picks"] / n if n else 0.0,
                "targeted_ban_rate": v["targeted_bans"] / n if n else 0.0,
                "own_ban_rate": v["own_bans"] / n if n else 0.0,
                "role": v["roles"].most_common(1)[0][0] if v["roles"] else None,
            }
        self._prof_cache[key] = out
        return out

    def team_strength(self, team: str, since: str | None = None) -> float:
        gs = self.team_games(team, since=since)
        w = sum(1 for g in gs if g.won(team))
        d = sum(1 for g in gs if g.won(team) is not None)
        return smoothed_wr(w, d, strength=6.0)

    def win_probability(self, our_team: str, opponent: str, our_picks: list[str], opp_picks: list[str],
                        our_side: str = "blue", _since: str | None = None) -> dict:
        """Win probability from the trained, chronologically validated logistic regression."""
        return self.model.predict_our(our_team, opponent, our_picks, opp_picks, our_side)

    # ------------------------------------------------------------------ role-aware recommendations
    def _pair_stats(self) -> dict:
        """Historical matchup (champion vs enemy champion) and synergy (allied pair) records."""
        if self._pair_cache is not None:
            return self._pair_cache
        mu_n: Counter = Counter()
        mu_w: Counter = Counter()
        lane_n: Counter = Counter()
        lane_w: Counter = Counter()
        sy_n: Counter = Counter()
        sy_w: Counter = Counter()
        recent = self.recent_patches(3)
        meta_n: Counter = Counter()
        meta_w: Counter = Counter()
        meta_games = 0
        for g in self.games:
            pb, pr = g.picks[g.blue], g.picks[g.red]
            bw = bool(g.won(g.blue))
            for i, c in enumerate(pb):
                for j, e in enumerate(pr):
                    mu_n[(c, e)] += 1
                    mu_w[(c, e)] += int(bw)
                    mu_n[(e, c)] += 1
                    mu_w[(e, c)] += int(not bw)
                    if i == j:
                        lane_n[(c, e)] += 1
                        lane_w[(c, e)] += int(bw)
                        lane_n[(e, c)] += 1
                        lane_w[(e, c)] += int(not bw)
            for picks, won in ((pb, bw), (pr, not bw)):
                for a, b in itertools.combinations(sorted(picks), 2):
                    sy_n[(a, b)] += 1
                    sy_w[(a, b)] += int(won)
            if g.patch in recent:
                meta_games += 1
                for team in (g.blue, g.red):
                    for c in g.picks[team]:
                        meta_n[c] += 1
                        meta_w[c] += int(bool(g.won(team)))
        self._pair_cache = {
            "mu_n": mu_n, "mu_w": mu_w, "lane_n": lane_n, "lane_w": lane_w,
            "sy_n": sy_n, "sy_w": sy_w, "meta_n": meta_n, "meta_w": meta_w,
            "meta_games": meta_games, "meta_patches": sorted(recent),
        }
        return self._pair_cache

    def role_state(self, our_picks: list[str], opp_picks: list[str]) -> dict:
        return {"ours": self.roles.assign(our_picks), "opponent": self.roles.assign(opp_picks)}

    def role_aware_picks(self, team: str, team_picks: list[str], enemy_picks: list[str],
                         unavailable: set[str], pool: set[str], since: str | None = None,
                         limit: int = 10) -> dict:
        """Rank available champions for the roles the team still has open.

        Score = weighted blend of
          comfort   team's own pick rate and shrunk win rate on the champion
          meta      champion presence and win rate on the latest patches
          counter   historical win rate of the champion against the enemy champions already picked
                    (lane matchup weighted extra when the enemy champion plays the same role)
          synergy   historical win rate of the champion together with allied champions already picked
        Every recommendation carries the sample sizes behind each component.
        """
        ps = self._pair_stats()
        prof = self._team_champ_profile(team, since)
        glob = self.global_champ_stats(since)
        ours = self.roles.assign(team_picks)
        enemy = self.roles.assign(enemy_picks)
        open_roles = ours["open_roles"]
        enemy_role_of = {a["champion"]: a["role"] for a in enemy["assignments"]}
        team_games = len(self.team_games(team, since=since))
        meta_games = max(ps["meta_games"], 1)
        rows: list[dict] = []
        by_role: dict[str, list] = {r: [] for r in open_roles}
        if not open_roles:
            return {"open_roles": [], "recommendations": [], "by_role": {}, "roles": ours}
        for c in pool:
            if c in unavailable:
                continue
            viable = [r for r in self.roles.viable_roles(c) if r in open_roles]
            if not viable:
                continue
            dist = self.roles.distribution(c)
            role = max(viable, key=lambda r: dist[r])
            u = prof.get(c, {})
            g_games = glob["picks"][c]
            g_wr = smoothed_wr(glob["wins"][c], g_games, strength=10.0)
            u_n = u.get("picks", 0)
            u_wr = smoothed_wr(u.get("pick_wins", 0), u_n, prior=g_wr, strength=3.0)
            u_rate = u.get("pick_rate", 0.0)
            comfort = 0.6 * min(u_rate / 0.25, 1.0) + 0.4 * (u_wr - 0.5) * 2

            m_n = ps["meta_n"][c]
            presence = m_n / meta_games
            m_wr = smoothed_wr(ps["meta_w"][c], m_n, prior=0.5, strength=10.0)
            meta = 0.5 * min(presence / 0.30, 1.0) + 0.5 * (m_wr - 0.5) * 2

            matchups = []
            num = den = 0.0
            for e in enemy_picks:
                n = ps["mu_n"][(c, e)]
                w = ps["mu_w"][(c, e)]
                ln = ps["lane_n"][(c, e)]
                lw = ps["lane_w"][(c, e)]
                same = enemy_role_of.get(e) == role
                shr = (w + 4.0) / (n + 8.0)
                weight = (n / (n + 8.0)) * (1.5 if same else 1.0)
                num += weight * (shr - 0.5) * 2
                den += weight
                matchups.append({
                    "enemy": e, "enemy_role": enemy_role_of.get(e), "same_role": same,
                    "games": n, "wins": w, "win_rate": _rate(w, n),
                    "lane_games": ln, "lane_wins": lw, "lane_win_rate": _rate(lw, ln),
                })
            counter = num / den if den else 0.0

            synergies = []
            snum = sden = 0.0
            for a in team_picks:
                key = (a, c) if a <= c else (c, a)
                n = ps["sy_n"][key]
                w = ps["sy_w"][key]
                shr = (w + 4.0) / (n + 8.0)
                weight = n / (n + 8.0)
                snum += weight * (shr - 0.5) * 2
                sden += weight
                synergies.append({"ally": a, "games": n, "wins": w, "win_rate": _rate(w, n)})
            synergy = snum / sden if sden else 0.0

            score = 0.32 * comfort + 0.22 * meta + 0.26 * counter + 0.20 * synergy
            reasons = []
            if u_n:
                reasons.append(f"{team} picked {c} {u_n}/{team_games} games, {u.get('pick_wins', 0)} wins")
            else:
                reasons.append(f"{team} has not picked {c} in this window")
            reasons.append(f"recent meta: {m_n} picks, {_rate(ps['meta_w'][c], m_n):.0%} wins")
            lane = [m for m in matchups if m["same_role"] and m["lane_games"]]
            if lane:
                m = max(lane, key=lambda x: x["lane_games"])
                reasons.append(f"lane vs {m['enemy']}: {m['lane_wins']}/{m['lane_games']} wins")
            elif matchups:
                tot_n = sum(m["games"] for m in matchups)
                tot_w = sum(m["wins"] for m in matchups)
                reasons.append(f"vs enemy picks so far: {tot_w}/{tot_n} team wins")
            if synergies:
                tot_n = sum(s["games"] for s in synergies)
                tot_w = sum(s["wins"] for s in synergies)
                reasons.append(f"with current allies: {tot_w}/{tot_n} wins")
            row = {
                "champion": c, "role": role, "fits_open_roles": viable,
                "role_share": round(dist[role], 3),
                "score": round(score, 4),
                "components": {"comfort": round(comfort, 3), "meta": round(meta, 3),
                               "counter": round(counter, 3), "synergy": round(synergy, 3)},
                "our_picks": u_n, "our_wins": u.get("pick_wins", 0),
                "our_pick_rate": round(u_rate, 4), "our_win_rate": _rate(u.get("pick_wins", 0), u_n),
                "team_games": team_games,
                "global_win_rate": _rate(glob["wins"][c], g_games), "global_games": g_games,
                "meta_picks": m_n, "meta_win_rate": _rate(ps["meta_w"][c], m_n),
                "matchups": matchups, "synergies": synergies,
                "is_counter_pick": bool(lane),
                "reason": "; ".join(reasons),
            }
            rows.append(row)
            for r in viable:
                by_role[r].append(row)
        rows.sort(key=lambda x: -x["score"])
        for r in by_role:
            by_role[r] = sorted(by_role[r], key=lambda x: -x["score"])[:5]
        return {"open_roles": open_roles, "recommendations": rows[:limit], "by_role": by_role,
                "roles": ours, "meta_patches": ps["meta_patches"]}

    # ------------------------------------------------------------------ v2 draft intelligence
    def _our_prob(self, our_team: str, opponent: str, our_side: str,
                  our_picks: list[str], opp_picks: list[str]) -> float:
        return self.model.predict_our(our_team, opponent, our_picks, opp_picks, our_side)["our_win_probability"]

    def draft_trajectory(self, our_team: str, opponent: str, our_side: str, timeline: list[dict]) -> dict:
        """Win probability before the draft and after every action taken so far.

        The trained model only uses picks (plus pre-draft team context), so bans leave the probability
        unchanged; the chart marks them as such instead of inventing a ban effect.
        """
        points = [{"n": 0, "label": "Before draft", "type": "start",
                   "our_win_probability": self._our_prob(our_team, opponent, our_side, [], [])}]
        our_picks: list[str] = []
        opp_picks: list[str] = []
        for t in timeline:
            ours = t["team"] == our_team
            if t["type"] == "pick":
                (our_picks if ours else opp_picks).append(t["champion"])
            p = self._our_prob(our_team, opponent, our_side, our_picks, opp_picks)
            delta = p - points[-1]["our_win_probability"]
            points.append({"n": t["n"], "side": t["side"], "type": t["type"], "team": t["team"],
                           "ours": ours, "champion": t["champion"], "our_win_probability": p,
                           "delta": round(delta, 4)})
        turning = None
        swings = [pt for pt in points[1:] if pt["type"] == "pick" and abs(pt["delta"]) >= 0.0005]
        if swings:
            best = max(swings, key=lambda pt: abs(pt["delta"]))
            turning = {"n": best["n"], "champion": best["champion"], "team": best["team"],
                       "ours": best["ours"], "delta": best["delta"],
                       "direction": "toward " + (our_team if best["delta"] > 0 else opponent)}
        return {"points": points, "turning_point": turning, "actions_done": len(timeline),
                "note": "Bans do not change the model probability because the model is trained on picks."}

    def _candidate_impacts(self, our_team: str, opponent: str, our_side: str, our_picks: list[str],
                           opp_picks: list[str], candidates: list[str], for_side: str) -> dict[str, float]:
        """Change in OUR win probability if `for_side` ('ours'/'opponent') added each candidate pick."""
        base = self._our_prob(our_team, opponent, our_side, our_picks, opp_picks)
        out = {}
        for c in candidates:
            if for_side == "ours":
                p = self._our_prob(our_team, opponent, our_side, our_picks + [c], opp_picks)
            else:
                p = self._our_prob(our_team, opponent, our_side, our_picks, opp_picks + [c])
            out[c] = round(p - base, 4)
        return out

    def threat_matrix(self, opponent: str, unavailable: set[str] | None = None,
                      since: str | None = None) -> dict:
        """Opponent signature picks by side and multi-role flex picks, from recorded games."""
        unavailable = unavailable or set()
        gs = self.team_games(opponent, since=since)
        side_games = {"blue": 0, "red": 0}
        picks = {"blue": Counter(), "red": Counter()}
        wins = {"blue": Counter(), "red": Counter()}
        bans_against = {"blue": Counter(), "red": Counter()}
        total = Counter()
        total_w = Counter()
        roles: dict[str, Counter] = defaultdict(Counter)
        for g in gs:
            side = g.side[opponent]
            side_games[side] += 1
            opp = g.opponent_of(opponent)
            for c in set(g.bans[opp]):
                bans_against[side][c] += 1
            for i, c in enumerate(g.picks[opponent]):
                picks[side][c] += 1
                total[c] += 1
                roles[c][ROLES[i]] += 1
                if g.won(opponent):
                    wins[side][c] += 1
                    total_w[c] += 1

        def side_rows(side: str) -> list[dict]:
            rows = []
            for c, k in picks[side].most_common(8):
                rows.append({"champion": c, "picks": k, "side_games": side_games[side],
                             "pick_rate": _rate(k, side_games[side]),
                             "wins": wins[side][c], "win_rate": _rate(wins[side][c], k),
                             "banned_against": bans_against[side][c],
                             "role": roles[c].most_common(1)[0][0],
                             "available": c not in unavailable})
            return rows

        flex = []
        for c, k in total.items():
            viable = [r for r in ROLES if roles[c][r] >= 2 and roles[c][r] / k >= 0.15]
            if len(viable) >= 2 and k >= 3:
                flex.append({"champion": c, "picks": k, "wins": total_w[c], "win_rate": _rate(total_w[c], k),
                             "roles": [{"role": r, "games": roles[c][r], "share": _rate(roles[c][r], k)}
                                       for r in viable],
                             "available": c not in unavailable})
        flex.sort(key=lambda r: (-len(r["roles"]), -r["picks"]))
        return {"opponent": opponent, "games": len(gs), "side_games": side_games,
                "blue_side": side_rows("blue"), "red_side": side_rows("red"), "flex_picks": flex[:8],
                "since": since}

    def fearless_series_planner(self, our_team: str, opponent: str, previous_games: list[dict],
                                since: str | None = None) -> dict:
        """Champion exhaustion across a Fearless series: which signature picks each side has already used."""
        used_by = {our_team: set(), opponent: set()}
        locked: set[str] = set()
        for pg in previous_games:
            used_by[our_team] |= set(pg.get("our", []))
            used_by[opponent] |= set(pg.get("opp", []))
            locked |= set(pg.get("our", [])) | set(pg.get("opp", []))

        def pool_rows(team: str) -> dict:
            pools = self._role_pool_counts(team, since)
            rows = []
            remaining_total = 0
            pool_total = 0
            for r in ROLES:
                champs = pools["pools"][r]
                top = [c for c, _ in champs.most_common(5)]
                remaining = [c for c in champs if c not in locked]
                remaining_total += len(remaining)
                pool_total += len(champs)
                rows.append({"role": r, "pool_size": len(champs), "remaining": len(remaining),
                             "top_champions": [{"champion": c, "games": champs[c],
                                                "wins": pools["wins"][r][c],
                                                "locked": c in locked,
                                                "used_by": our_team if c in used_by[our_team] else (
                                                    opponent if c in used_by[opponent] else None)}
                                               for c in top],
                             "top_locked": sum(1 for c in top if c in locked)})
            share = remaining_total / pool_total if pool_total else None
            level = "none"
            if previous_games and share is not None:
                level = "high" if share < 0.6 else ("medium" if share < 0.8 else "low")
            return {"team": team, "roles": rows, "pool_slots": pool_total, "remaining_slots": remaining_total,
                    "remaining_share": round(share, 3) if share is not None else None, "pressure": level}

        return {"games_played": len(previous_games), "locked": sorted(locked),
                "ours": pool_rows(our_team), "opponent": pool_rows(opponent),
                "note": "Pool slots count distinct champions per role; a flex champion counts in each role it played."}

    def draft_intelligence(self, our_team, opponent, our_side, timeline, our_picks, opp_picks,
                           unavailable, pool, on_clock, previous_games, fearless, since) -> dict:
        out: dict = {}
        out["trajectory"] = self.draft_trajectory(our_team, opponent, our_side, timeline)
        out["compositions"] = {
            "ours": {"team": our_team, **composition(our_picks)},
            "opponent": {"team": opponent, **composition(opp_picks)},
            "source": "Curated champion tags (damage type, power curve, draft traits); counts, not statistics.",
        }
        out["threat_matrix"] = self.threat_matrix(opponent, unavailable, since)
        out["fearless_planner"] = self.fearless_series_planner(
            our_team, opponent, previous_games[:4] if fearless else [], since)

        # Model impact of each candidate action for the side on the clock.
        impacts: dict = {"action": None, "team": None, "candidates": []}
        if on_clock is not None:
            cands = sorted(pool - unavailable)
            side = "ours" if on_clock["ours"] else "opponent"
            if on_clock["type"] == "pick":
                deltas = self._candidate_impacts(our_team, opponent, our_side, our_picks, opp_picks, cands, side)
                rows = [{"champion": c, "delta_our_win_probability": d} for c, d in deltas.items()]
                rows.sort(key=lambda r: -r["delta_our_win_probability"] if side == "ours"
                          else r["delta_our_win_probability"])
                impacts = {"action": "pick", "team": on_clock["team"], "ours": on_clock["ours"],
                           "candidates": rows[:8],
                           "meaning": "Change in our win probability if this champion is picked now."}
            else:
                # A ban does not change the model probability; show what the denied pick would be worth
                # to the side that would otherwise pick it (the other team).
                target = "opponent" if on_clock["ours"] else "ours"
                deltas = self._candidate_impacts(our_team, opponent, our_side, our_picks, opp_picks, cands, target)
                rows = [{"champion": c, "denied_value": round(-d if target == "opponent" else d, 4),
                         "delta_if_target_picks": d} for c, d in deltas.items()]
                rows.sort(key=lambda r: -r["denied_value"])
                impacts = {"action": "ban", "team": on_clock["team"], "ours": on_clock["ours"],
                           "denies": opponent if target == "opponent" else our_team,
                           "candidates": rows[:8],
                           "meaning": "How much our win probability would move against the banning side if the "
                                      "denied team picked this champion instead."}
        out["model_impacts"] = impacts
        return out

    def annotate_model_deltas(self, result: dict, our_team: str, opponent: str, our_side: str) -> None:
        """Attach the model's win-probability change for each recommended champion."""
        our_picks, opp_picks = result["our_picks"], result["opp_picks"]
        base = self._our_prob(our_team, opponent, our_side, our_picks, opp_picks)

        def delta(c: str, side: str) -> float:
            if side == "ours":
                p = self._our_prob(our_team, opponent, our_side, our_picks + [c], opp_picks)
            else:
                p = self._our_prob(our_team, opponent, our_side, our_picks, opp_picks + [c])
            return round(p - base, 4)

        for key, side in (("role_recommendations", "ours"), ("opponent_role_recommendations", "opponent")):
            rr = result.get(key) or {}
            seen = set()
            rows = list(rr.get("recommendations", []))
            for lst in (rr.get("by_role") or {}).values():
                rows.extend(lst)
            for row in rows:
                if id(row) in seen:
                    continue
                seen.add(id(row))
                row["model_delta"] = delta(row["champion"], side)
        for row in result.get("ban_recommendations", []):
            # value of denying this champion to the opponent: how far our win probability would fall
            row["denial_value"] = round(-delta(row["champion"], "opponent"), 4)
        for row in result.get("pick_recommendations", []):
            if "model_delta" not in row:
                row["model_delta"] = delta(row["champion"], "ours")
        result["model_delta_note"] = (
            "model_delta: change in our win probability if that team picked the champion next, "
            "holding everything else fixed. denial_value: how much our win probability would drop if the "
            "opponent picked the champion.")

    # ------------------------------------------------------------------ insights
    def insights(self, opponent: str, our_team: str = DEFAULT_TEAM, since: str | None = None) -> list[dict]:
        opponent = self.resolve_team(opponent) or opponent
        our_team = self.resolve_team(our_team) or our_team
        s = self.scout(opponent, since=since)
        out: list[dict] = []
        n = s["games"]
        if n == 0:
            return [{"title": "No data", "detail": f"No games found for {opponent} with these filters.", "sample": 0}]

        if s["picks"]:
            top = s["picks"][0]
            out.append({
                "title": f"{opponent} prioritises {top['champion']}",
                "detail": (f"{top['champion']} was picked in {top['count']}/{n} games ({top['rate']:.0%}), "
                           f"winning {top['wins']} of them ({top['win_rate']:.0%})."),
                "sample": n, "kind": "tendency",
            })
        if s["targeted_bans"]:
            tb = s["targeted_bans"][0]
            out.append({
                "title": f"Opponents most often ban {tb['champion']} against {opponent}",
                "detail": (f"{tb['champion']} was banned against {opponent} in {tb['count']}/{n} games ({tb['rate']:.0%}). "
                           "Treat it as a recognised threat in their pool."),
                "sample": n, "kind": "tendency",
            })
        if s["blue_side_picks"]:
            bf = s["blue_side_picks"][0]
            bg = s["sides"]["blue"]["games"]
            out.append({
                "title": f"Blue-side staple: {bf['champion']}",
                "detail": f"On blue side {opponent} picked {bf['champion']} {bf['count']}/{bg} times ({bf['rate']:.0%}).",
                "sample": bg, "kind": "tendency",
            })

        # Fearless shift
        g1 = s["picks_by_game_number"]["1"]
        later_games = s["picks_by_game_number"]["2"]["games"] + s["picks_by_game_number"]["3+"]["games"]
        if g1["top"] and later_games >= 3:
            fav = g1["top"][0]
            later = Counter()
            for b in ("2", "3+"):
                for row in s["picks_by_game_number"][b]["top"]:
                    later[row["champion"]] += row["count"]
            # count precisely
            gs = self.team_games(opponent, since=since)
            later_count = sum(1 for g in gs if g.game_number > 1 and fav["champion"] in g.picks[opponent])
            out.append({
                "title": f"Fearless effect on {fav['champion']}",
                "detail": (f"{fav['champion']} is {opponent}'s most common game-1 pick ({fav['count']}/{g1['games']} game 1s, "
                           f"{fav['rate']:.0%}). In later games of a series they picked it {later_count}/{later_games} times "
                           f"({_rate(later_count, later_games):.0%}), because Fearless removes champions already picked."),
                "sample": later_games, "kind": "fearless",
            })
        fl = s["fearless"]
        if fl["3+"]["games"] >= 2:
            out.append({
                "title": "Deep-series record",
                "detail": (f"In games 3-5 {opponent} went {fl['3+']['win_rate']:.0%} over {fl['3+']['games']} games, "
                           f"vs {fl['1']['win_rate']:.0%} in game 1 ({fl['1']['games']} games)."),
                "sample": fl["3+"]["games"], "kind": "fearless",
            })

        # Ban recommendation with counterfactual: opponent win rate when their top champ is removed
        state = self.draft_state(opponent, our_side="blue", our_team=our_team, since=since)
        if state["ban_recommendations"]:
            b = state["ban_recommendations"][0]
            gs = self.team_games(opponent, since=since)
            with_c = [g for g in gs if b["champion"] in g.picks[opponent]]
            without = [g for g in gs if b["champion"] not in g.picks[opponent] and b["champion"] not in g.bans[g.opponent_of(opponent)]]
            if with_c and without:
                wr_with = _rate(sum(1 for g in with_c if g.won(opponent)), len(with_c))
                wr_without = _rate(sum(1 for g in without if g.won(opponent)), len(without))
                out.append({
                    "title": f"Suggested priority ban: {b['champion']}",
                    "detail": (f"{b['reason']}. {opponent} won {wr_with:.0%} of {len(with_c)} games with {b['champion']} "
                               f"and {wr_without:.0%} of {len(without)} games where it was neither picked by them nor banned against them."),
                    "sample": len(with_c) + len(without), "kind": "recommendation",
                })

        h2h = self.head_to_head(our_team, opponent, since=since)
        if h2h["games"]:
            out.append({
                "title": f"Head-to-head vs {our_team}",
                "detail": (f"{our_team} won {h2h['wins']}/{h2h['games']} games against {opponent} in the sample."
                           + (f" {opponent}'s most picked champion in those games: {h2h['opponent_picks'][0]['champion']} "
                              f"({h2h['opponent_picks'][0]['count']}x)." if h2h["opponent_picks"] else "")),
                "sample": h2h["games"], "kind": "h2h",
            })
        return out



    # ------------------------------------------------------------------ pre-match dossier
    def _role_pool_counts(self, team: str, since: str | None = None) -> dict[str, dict[str, Counter]]:
        pools: dict[str, Counter] = {r: Counter() for r in ROLES}
        wins: dict[str, Counter] = {r: Counter() for r in ROLES}
        for g in self.team_games(team, since=since):
            for i, c in enumerate(g.picks[team]):
                pools[ROLES[i]][c] += 1
                if g.won(team):
                    wins[ROLES[i]][c] += 1
        return {"pools": pools, "wins": wins}

    def fearless_pressure(self, team: str, opponent: str, since: str | None = None) -> list[dict]:
        """Role-by-role view of how Fearless locks thin each side's champion pool in games 2-5.

        For every series the team played, champions picked by either side in earlier games are locked.
        We measure, per role, how many of the team's distinct champions in that role were still
        available at the start of games 2, 3 and 4+, and which champions the team actually fell back on.
        """
        out = []
        data = {}
        for side_team in (team, opponent):
            pools = self._role_pool_counts(side_team, since)["pools"]
            gs = self.team_games(side_team, since=since)
            mids = {g.match_id for g in gs}
            stats = {b: {r: [] for r in ROLES} for b in ("2", "3", "4+")}
            fallback = {r: Counter() for r in ROLES}
            comfort_locked = {r: Counter() for r in ROLES}
            for mid in mids:
                series = self.by_match[mid]
                used: set[str] = set()
                for g in series:
                    if g.has(side_team) and g.game_number >= 2:
                        b = "2" if g.game_number == 2 else ("3" if g.game_number == 3 else "4+")
                        for r in ROLES:
                            champs = set(pools[r])
                            if champs:
                                stats[b][r].append(len(champs - used) / len(champs))
                            top = [c for c, _ in pools[r].most_common(3)]
                            for c in top:
                                if c in used:
                                    comfort_locked[r][c] += 1
                        for i, c in enumerate(g.picks[side_team]):
                            fallback[ROLES[i]][c] += 1
                    used |= set(g.picks[g.blue]) | set(g.picks[g.red])
            data[side_team] = {"stats": stats, "fallback": fallback, "comfort_locked": comfort_locked,
                               "pools": pools}
        for r in ROLES:
            row = {"role": r}
            for label, side_team in (("ours", team), ("opponent", opponent)):
                d = data[side_team]
                avail = {}
                for b in ("2", "3", "4+"):
                    vals = d["stats"][b][r]
                    avail[b] = {"share_available": round(sum(vals) / len(vals), 3) if vals else None,
                                "games": len(vals)}
                row[label] = {
                    "team": side_team,
                    "pool_size": len(d["pools"][r]),
                    "top_champions": [{"champion": c, "count": k} for c, k in d["pools"][r].most_common(5)],
                    "availability": avail,
                    "later_game_picks": [{"champion": c, "count": k} for c, k in d["fallback"][r].most_common(4)],
                    "comfort_locked_counts": [{"champion": c, "count": k}
                                              for c, k in d["comfort_locked"][r].most_common(3)],
                }
            out.append(row)
        return out

    def scouting_report(self, opponent: str, our_team: str = DEFAULT_TEAM, since: str | None = None) -> dict:
        opponent = self.resolve_team(opponent) or opponent
        our_team = self.resolve_team(our_team) or our_team
        opp = self.scout(opponent, since=since)
        ours = self.scout(our_team, since=since)
        h2h = self.head_to_head(our_team, opponent, since=since)
        insights = self.insights(opponent, our_team=our_team, since=since)
        state = self.draft_state(opponent, our_side="blue", our_team=our_team, since=since)
        opp_pools = self._role_pool_counts(opponent, since)
        our_pools = self._role_pool_counts(our_team, since)
        roles = []
        for r in ROLES:
            def rows(d):
                return [{"champion": c, "count": k, "wins": d["wins"][r][c], "win_rate": _rate(d["wins"][r][c], k)}
                        for c, k in d["pools"][r].most_common(6)]
            roles.append({"role": r, "ours": rows(our_pools), "opponent": rows(opp_pools),
                          "ours_pool_size": len(our_pools["pools"][r]),
                          "opponent_pool_size": len(opp_pools["pools"][r])})
        pre = self.model.predict_our(our_team, opponent, [], [], "blue")
        pre_red = self.model.predict_our(our_team, opponent, [], [], "red")
        return {
            "our_team": our_team, "opponent": opponent, "since": since,
            "generated_from": {"games": len(self.games), "date_min": self.date_min, "date_max": self.date_max,
                               "source": self.source},
            "ours": {k: ours[k] for k in ("games", "series", "wins", "win_rate", "sides", "date_range")},
            "opponent_summary": {k: opp[k] for k in ("games", "series", "wins", "win_rate", "sides", "date_range")},
            "insights": insights,
            "priority_bans": state["ban_recommendations"][:6],
            "first_pick_ideas": state["role_recommendations"]["recommendations"][:8],
            "fearless": {"ours": ours["fearless"], "opponent": opp["fearless"],
                         "opponent_picks_by_game_number": opp["picks_by_game_number"],
                         "pressure": self.fearless_pressure(our_team, opponent, since)},
            "role_comparison": roles,
            "h2h": h2h,
            "pre_draft_win_probability": {"blue": pre["our_win_probability"], "red": pre_red["our_win_probability"],
                                          "note": pre["note"]},
            "model_validation": self.model.validation_summary(),
            "opponent_targeted_bans": opp["targeted_bans"][:8],
            "threat_matrix": self.threat_matrix(opponent, set(), since),
            "opponent_own_bans": opp["own_bans"][:8],
            "recent_series": opp["recent_series"][:5],
        }


_ENGINE: DraftScout | None = None


def get_engine() -> DraftScout:
    global _ENGINE
    if _ENGINE is None:
        _ENGINE = DraftScout()
    return _ENGINE
