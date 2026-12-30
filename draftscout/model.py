"""Runtime win-probability model for C9 Draft Room (standard library only).

Loads the weights fitted by scripts/train_model.py (data/win_model.json) and rebuilds the same
walk-forward statistics over the bundled dataset, so a prediction for an upcoming draft uses every
recorded game. Partial drafts are handled by treating picks not yet made as contributing zero to the
draft features (the model is additive over picks, matchup pairs and allied pairs).
"""
from __future__ import annotations

import itertools
import json
from collections import deque
from datetime import date
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "data" / "win_model.json"


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1 / (1 + math.exp(-x))
    e = math.exp(x)
    return e / (1 + e)


class WinModel:
    def __init__(self, games, path: Path | None = None):
        spec = json.loads(Path(path or MODEL_PATH).read_text(encoding="utf-8"))
        self.spec = spec
        self.features: list[str] = spec["features"]
        self.w = [spec["weights"][f] for f in self.features]
        self.k = float(spec["hyperparameters"]["elo_k"])
        self.elo: dict[str, float] = defaultdict(lambda: float(spec.get("elo_start", 1500.0)))
        self.cp: dict[str, float] = defaultdict(float)
        self.cw: dict[str, float] = defaultdict(float)
        self.tp: dict[tuple, float] = defaultdict(float)
        self.tw: dict[tuple, float] = defaultdict(float)
        self.mp: dict[tuple, float] = defaultdict(float)
        self.mw: dict[tuple, float] = defaultdict(float)
        self.sp: dict[tuple, float] = defaultdict(float)
        self.sw: dict[tuple, float] = defaultdict(float)
        hp = spec["hyperparameters"]
        self.half_life = float(hp.get("half_life_days", 14.0))
        self.dcp: dict[str, float] = defaultdict(float)
        self.dcw: dict[str, float] = defaultdict(float)
        self.last_day: date | None = None
        self.form: dict[str, deque] = defaultdict(lambda: deque(maxlen=int(hp.get("form_window", 10))))
        self.h2h: dict[tuple, list] = defaultdict(lambda: [0.0, 0.0])
        self.team_games: dict[str, int] = defaultdict(int)
        self.league_k = float(hp.get("league_k", 24.0))
        self.league_elo: dict[str, float] = defaultdict(lambda: 1500.0)
        self.team_league_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.opp_elo_sum: dict[str, float] = defaultdict(float)
        self.opp_elo_cnt: dict[str, int] = defaultdict(int)
        ordered = sorted((g for g in games if g.winner in (g.blue, g.red)),
                         key=lambda g: (g.date, g.match_id or "", g.game_number))
        for g in ordered:
            self.advance_day(g.date)
            self._update(g.blue, g.red, g.picks[g.blue], g.picks[g.red], g.winner == g.blue, g.league, getattr(g, "region", None))

    # --- statistics (identical definitions to scripts/train_model.py) ---
    def champ_wr(self, c: str) -> float:
        return (self.cw[c] + 10.0) / (self.cp[c] + 20.0)

    def elo_expect(self, a: str, b: str) -> float:
        return 1 / (1 + 10 ** ((self.elo[b] - self.elo[a]) / 400))

    def team_comfort(self, team: str, c: str) -> tuple[float, float]:
        base = self.champ_wr(c)
        n = self.tp[(team, c)]
        return (self.tw[(team, c)] + 3.0 * base) / (n + 3.0) - base, min(n, 10.0) / 10.0

    def matchup_value(self, c: str, e: str) -> float:
        n = self.mp[(c, e)]
        if not n:
            return 0.0
        return n / (n + 30.0) * (self.mw[(c, e)] / n - 0.5)

    def matchup_record(self, c: str, e: str) -> tuple[int, int]:
        return int(round(self.mw[(c, e)])), int(round(self.mp[(c, e)]))

    def synergy_value(self, a: str, b: str) -> float:
        key = (a, b) if a <= b else (b, a)
        n = self.sp[key]
        if n < 5:
            return 0.0
        return n / (n + 20.0) * (self.sw[key] / n - 0.5)

    def synergy_record(self, a: str, b: str) -> tuple[int, int]:
        key = (a, b) if a <= b else (b, a)
        return int(round(self.sw[key])), int(round(self.sp[key]))

    def advance_day(self, day: str) -> None:
        d = date.fromisoformat(day)
        if self.last_day is not None and d > self.last_day:
            f = 0.5 ** ((d - self.last_day).days / self.half_life)
            for dct in (self.dcp, self.dcw):
                for key in list(dct):
                    dct[key] *= f
        self.last_day = d

    def recent_champ_wr(self, c: str) -> float:
        return (self.dcw[c] + 5.0) / (self.dcp[c] + 10.0)

    def head_to_head(self, blue: str, red: str) -> tuple[float, int, int]:
        wins, n = self.h2h[(blue, red)]
        return ((wins + 1.0) / (n + 2.0) - 0.5 if n else 0.0), int(round(wins)), int(round(n))

    def recent_form(self, team: str) -> tuple[float, int]:
        f = self.form[team]
        return (sum(f) / len(f) if f else 0.5), len(f)

    def primary_league(self, team: str) -> str | None:
        counts = self.team_league_counts.get(team)
        return max(counts.items(), key=lambda kv: kv[1])[0] if counts else None

    def league_elo_expect(self, blue: str, red: str) -> tuple[float, str | None, str | None]:
        blg, rlg = self.primary_league(blue), self.primary_league(red)
        if blg and rlg and blg != rlg:
            return 1 / (1 + 10 ** ((self.league_elo[rlg] - self.league_elo[blg]) / 400)), blg, rlg
        return 0.5, blg, rlg

    def sos_diff(self, blue: str, red: str) -> float:
        b = (self.opp_elo_sum[blue] + 1500.0 * 5.0) / (self.opp_elo_cnt[blue] + 5.0)
        r = (self.opp_elo_sum[red] + 1500.0 * 5.0) / (self.opp_elo_cnt[red] + 5.0)
        return (b - r) / 100.0

    def _update(self, blue, red, pb, pr, blue_won, league: str | None = None, region: str | None = None) -> None:
        y = 1.0 if blue_won else 0.0
        eb_before, er_before = self.elo[blue], self.elo[red]
        self.opp_elo_sum[blue] += er_before
        self.opp_elo_cnt[blue] += 1
        self.opp_elo_sum[red] += eb_before
        self.opp_elo_cnt[red] += 1
        le_p, blg, rlg = self.league_elo_expect(blue, red)
        if blg and rlg and blg != rlg:
            self.league_elo[blg] += self.league_k * (y - le_p)
            self.league_elo[rlg] -= self.league_k * (y - le_p)
        if league and region != "International":
            self.team_league_counts[blue][league] += 1
            self.team_league_counts[red][league] += 1
        self.form[blue].append(y)
        self.form[red].append(1.0 - y)
        self.h2h[(blue, red)][0] += y
        self.h2h[(blue, red)][1] += 1
        self.h2h[(red, blue)][0] += 1.0 - y
        self.h2h[(red, blue)][1] += 1
        self.team_games[blue] += 1
        self.team_games[red] += 1
        eb = self.elo_expect(blue, red)
        self.elo[blue] += self.k * (y - eb)
        self.elo[red] -= self.k * (y - eb)
        for picks, team, win in ((pb, blue, y), (pr, red, 1.0 - y)):
            for c in picks:
                self.cp[c] += 1
                self.cw[c] += win
                self.dcp[c] += 1
                self.dcw[c] += win
                self.tp[(team, c)] += 1
                self.tw[(team, c)] += win
            for a, b in itertools.combinations(sorted(picks), 2):
                self.sp[(a, b)] += 1
                self.sw[(a, b)] += win
        for c in pb:
            for e in pr:
                self.mp[(c, e)] += 1
                self.mw[(c, e)] += y
                self.mp[(e, c)] += 1
                self.mw[(e, c)] += 1.0 - y

    # --- prediction ---
    def feature_vector(self, blue: str, red: str, pb: list[str], pr: list[str]) -> list[float]:
        cb = [self.team_comfort(blue, c) for c in pb]
        cr = [self.team_comfort(red, c) for c in pr]
        return [
            1.0,
            logit(self.elo_expect(blue, red)),
            sum(self.champ_wr(c) - 0.5 for c in pb) - sum(self.champ_wr(c) - 0.5 for c in pr),
            sum(x[0] for x in cb) - sum(x[0] for x in cr),
            sum(x[1] for x in cb) - sum(x[1] for x in cr),
            sum(self.matchup_value(c, e) for c in pb for e in pr),
            sum(self.synergy_value(a, b) for a, b in itertools.combinations(sorted(pb), 2))
            - sum(self.synergy_value(a, b) for a, b in itertools.combinations(sorted(pr), 2)),
            self.head_to_head(blue, red)[0],
            sum(self.recent_champ_wr(c) - 0.5 for c in pb) - sum(self.recent_champ_wr(c) - 0.5 for c in pr),
            self.recent_form(blue)[0] - self.recent_form(red)[0],
            math.log1p(self.team_games[blue]) - math.log1p(self.team_games[red]),
            logit(self.league_elo_expect(blue, red)[0]),
            self.sos_diff(blue, red),
        ]

    def predict_blue(self, blue: str, red: str, pb: list[str], pr: list[str]) -> tuple[float, list[float]]:
        x = self.feature_vector(blue, red, pb, pr)
        if len(x) != len(self.w):
            raise ValueError(f"feature vector length {len(x)} != weights {len(self.w)}")
        contrib = [wi * xi for wi, xi in zip(self.w, x)]
        return sigmoid(sum(contrib)), contrib

    def predict_our(self, our_team: str, opponent: str, our_picks: list[str], opp_picks: list[str],
                    our_side: str = "blue") -> dict:
        if our_side == "blue":
            p_blue, contrib = self.predict_blue(our_team, opponent, our_picks, opp_picks)
            p_our = p_blue
            sign = 1
        else:
            p_blue, contrib = self.predict_blue(opponent, our_team, opp_picks, our_picks)
            p_our = 1 - p_blue
            sign = -1
        parts = {f: round(sign * c, 4) for f, c in zip(self.features, contrib)}
        draft_keys = ["champ_strength", "team_comfort", "comfort_games", "matchup", "synergy",
                      "recent_champ_strength"]
        context_keys = ["head_to_head", "recent_form", "experience", "league_elo", "strength_of_schedule"]
        elo_our = self.elo[our_team]
        elo_opp = self.elo[opponent]
        if our_side == "blue":
            _, hw, hn = self.head_to_head(our_team, opponent)
        else:
            _, lw, hn = self.head_to_head(opponent, our_team)
            hw = hn - lw
        fb, nb = self.recent_form(our_team)
        fr, nr = self.recent_form(opponent)
        tm = self.spec["test_metrics"]
        sp = self.spec["split"]
        return {
            "our_win_probability": round(p_our, 4),
            "components": {
                "team_strength_logodds": parts["elo"],
                "side_logodds": parts["bias"],
                "draft_logodds": round(sum(parts.get(k, 0.0) for k in draft_keys), 4),
                "context_logodds": round(sum(parts.get(k, 0.0) for k in context_keys), 4),
                "by_feature": parts,
                "our_elo": round(elo_our, 1),
                "opp_elo": round(elo_opp, 1),
                "h2h_our_wins": hw,
                "h2h_games": hn,
                "our_recent_form": round(fb, 3),
                "opp_recent_form": round(fr, 3),
                "form_window": self.form[our_team].maxlen,
            },
            "model": {
                "type": self.spec["model_type"],
                "version": self.spec.get("model_version", "v1"),
                "trained": True,
                "test_from": sp["test"]["from"], "test_to": sp["test"]["to"],
                "test_games": tm["games"],
                "test_accuracy": tm["accuracy"], "test_brier": tm["brier"], "test_log_loss": tm["log_loss"],
            },
            "note": (f"Trained L2 logistic regression; out-of-sample on {tm['games']} games "
                     f"({sp['test']['from']} to {sp['test']['to']}): accuracy {tm['accuracy']:.1%}, "
                     f"Brier {tm['brier']:.3f}, log-loss {tm['log_loss']:.3f}."),
        }

    def validation_summary(self) -> dict:
        s = self.spec
        return {
            "model_type": s["model_type"],
            "model_version": s.get("model_version", "v1"),
            "features": s["features"],
            "weights": s["weights"],
            "hyperparameters": s["hyperparameters"],
            "split": s["split"],
            "train_metrics": s["train_metrics"],
            "test_metrics": s["test_metrics"],
            "baselines_test": s["baselines_test"],
            "ablations_test": s["ablations_test"],
            "calibration_test": s["calibration_test"],
        }
