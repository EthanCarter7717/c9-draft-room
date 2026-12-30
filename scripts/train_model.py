#!/usr/bin/env python3
"""Train and chronologically validate the draft win-probability model (standard library only).

Model: L2-regularised logistic regression for P(blue side wins), with pre-game features that only
use information available before each game (walk-forward statistics):

  bias             blue-side intercept
  elo              logit of the blue win expectancy from Elo ratings (K=%(k)s, start 1500)
  champ_strength   sum over blue picks of (champion win rate - 0.5) minus the same for red picks
  team_comfort     sum over blue picks of (team's shrunk win rate on the champion - champion win rate), minus red
  comfort_games    sum over blue picks of min(team games on champion, 10)/10, minus red
  matchup          sum over all 5x5 blue-pick vs red-pick pairs of shrunk (historical win rate - 0.5)
  synergy          sum over blue allied pairs of shrunk (pair win rate - 0.5), minus red pairs
  head_to_head     blue win rate in earlier meetings of the two teams, shrunk to 0.5 (0 if never met)
  recent_champ_strength  champion win rates with a 14-day half-life decay, blue picks minus red picks
  recent_form      blue win rate over its last 10 games minus red's (0.5 before any game)
  experience       log(1 + earlier games) of blue minus red
  league_elo       logit of cross-league Elo expectancy between teams' primary domestic leagues
  strength_of_schedule  difference in average prior opponent Elo (in 100s, shrunk to 1500)

Split: train on games before %(cut)s, test out-of-sample on games from %(cut)s onward.
Hyper-parameters (K, L2) are chosen on a validation slice inside the training period
(%(val)s .. %(cut)s), never on the test set.

Outputs:
  data/win_model.json      fitted weights + validation metrics (loaded by the app at runtime)
  data/model_report.json   full experiment table (all candidates, baselines)

Usage:  python3 scripts/train_model.py
"""
from __future__ import annotations

import gzip
import itertools
from collections import deque
from datetime import date
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "games.json.gz"
CUT = "2026-10-01"
VAL = "2026-07-01"
FEATURES = ["bias", "elo", "champ_strength", "team_comfort", "comfort_games", "matchup", "synergy",
            "head_to_head", "recent_champ_strength", "recent_form", "experience",
            "league_elo", "strength_of_schedule"]
V1_FEATURES = FEATURES[:7]
K_GRID = [32, 48, 64, 80]
L2_GRID = [3.0, 10.0, 30.0, 100.0]
HALF_LIFE_GRID = [14.0, 21.0, 30.0, 45.0, 60.0]
FORM_WINDOW = 10
LEAGUE_K = 24.0


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    if x >= 0:
        return 1 / (1 + math.exp(-x))
    e = math.exp(x)
    return e / (1 + e)


class FeatureState:
    """Walk-forward statistics. Call features() before update() for each game."""

    def __init__(self, k: float = 24.0, half_life: float = 14.0):
        self.k = k
        self.half_life = half_life
        self.dcp: dict[str, float] = defaultdict(float)
        self.dcw: dict[str, float] = defaultdict(float)
        self.last_day: date | None = None
        self.form: dict[str, deque] = defaultdict(lambda: deque(maxlen=FORM_WINDOW))
        self.h2h: dict[tuple, list] = defaultdict(lambda: [0.0, 0.0])  # (a, b) -> [a wins, games]
        self.team_games: dict[str, int] = defaultdict(int)
        self.league_elo: dict[str, float] = defaultdict(lambda: 1500.0)
        self.team_league_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        self.opp_elo_sum: dict[str, float] = defaultdict(float)
        self.opp_elo_cnt: dict[str, int] = defaultdict(int)
        self.elo: dict[str, float] = defaultdict(lambda: 1500.0)
        self.cp: dict[str, float] = defaultdict(float)
        self.cw: dict[str, float] = defaultdict(float)
        self.tp: dict[tuple, float] = defaultdict(float)
        self.tw: dict[tuple, float] = defaultdict(float)
        self.mp: dict[tuple, float] = defaultdict(float)
        self.mw: dict[tuple, float] = defaultdict(float)
        self.sp: dict[tuple, float] = defaultdict(float)
        self.sw: dict[tuple, float] = defaultdict(float)

    def champ_wr(self, c: str) -> float:
        return (self.cw[c] + 10.0) / (self.cp[c] + 20.0)

    def elo_expect(self, blue: str, red: str) -> float:
        return 1 / (1 + 10 ** ((self.elo[red] - self.elo[blue]) / 400))

    def team_comfort(self, team: str, c: str) -> tuple[float, float]:
        base = self.champ_wr(c)
        n = self.tp[(team, c)]
        return (self.tw[(team, c)] + 3.0 * base) / (n + 3.0) - base, min(n, 10.0) / 10.0

    def matchup_value(self, c: str, e: str) -> float:
        n = self.mp[(c, e)]
        if not n:
            return 0.0
        return n / (n + 30.0) * (self.mw[(c, e)] / n - 0.5)

    def synergy_value(self, a: str, b: str) -> float:
        key = (a, b) if a <= b else (b, a)
        n = self.sp[key]
        if n < 5:
            return 0.0
        return n / (n + 20.0) * (self.sw[key] / n - 0.5)

    def matchup_sum(self, blue_picks, red_picks) -> float:
        return sum(self.matchup_value(c, e) for c in blue_picks for e in red_picks)

    def synergy_sum(self, picks) -> float:
        return sum(self.synergy_value(a, b) for a, b in itertools.combinations(sorted(picks), 2))

    def advance_day(self, day: str) -> None:
        """Decay the recent champion statistics for every day that passed since the previous game."""
        d = date.fromisoformat(day)
        if self.last_day is not None and d > self.last_day:
            f = 0.5 ** ((d - self.last_day).days / self.half_life)
            for dct in (self.dcp, self.dcw):
                for key in list(dct):
                    dct[key] *= f
        self.last_day = d

    def recent_champ_wr(self, c: str) -> float:
        return (self.dcw[c] + 5.0) / (self.dcp[c] + 10.0)

    def head_to_head(self, blue: str, red: str) -> float:
        wins, n = self.h2h[(blue, red)]
        return (wins + 1.0) / (n + 2.0) - 0.5 if n else 0.0

    def recent_form(self, team: str) -> float:
        f = self.form[team]
        return sum(f) / len(f) if f else 0.5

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

    def features(self, blue: str, red: str, pb: list[str], pr: list[str]) -> list[float]:
        cb = [self.team_comfort(blue, c) for c in pb]
        cr = [self.team_comfort(red, c) for c in pr]
        return [
            1.0,
            logit(self.elo_expect(blue, red)),
            sum(self.champ_wr(c) - 0.5 for c in pb) - sum(self.champ_wr(c) - 0.5 for c in pr),
            sum(x[0] for x in cb) - sum(x[0] for x in cr),
            sum(x[1] for x in cb) - sum(x[1] for x in cr),
            self.matchup_sum(pb, pr),
            self.synergy_sum(pb) - self.synergy_sum(pr),
            self.head_to_head(blue, red),
            sum(self.recent_champ_wr(c) - 0.5 for c in pb) - sum(self.recent_champ_wr(c) - 0.5 for c in pr),
            self.recent_form(blue) - self.recent_form(red),
            math.log1p(self.team_games[blue]) - math.log1p(self.team_games[red]),
            logit(self.league_elo_expect(blue, red)[0]),
            self.sos_diff(blue, red),
        ]

    def update(self, blue: str, red: str, pb: list[str], pr: list[str], blue_won: bool,
               league: str | None = None, region: str | None = None) -> None:
        y = 1.0 if blue_won else 0.0
        eb_before, er_before = self.elo[blue], self.elo[red]
        self.opp_elo_sum[blue] += er_before
        self.opp_elo_cnt[blue] += 1
        self.opp_elo_sum[red] += eb_before
        self.opp_elo_cnt[red] += 1
        le_p, blg, rlg = self.league_elo_expect(blue, red)
        if blg and rlg and blg != rlg:
            self.league_elo[blg] += LEAGUE_K * (y - le_p)
            self.league_elo[rlg] -= LEAGUE_K * (y - le_p)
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


def load_games():
    with gzip.open(DATA, "rt", encoding="utf-8") as f:
        games = json.load(f)["games"]
    games = [g for g in games if g.get("winner") in (g["blue"], g["red"])]
    games.sort(key=lambda g: (g["date"], g["match_id"] or "", g["game_number"]))
    return games


def build(games, k, half_life=14.0):
    st = FeatureState(k, half_life)
    X, Y, D = [], [], []
    for g in games:
        pb, pr = g["picks_blue"], g["picks_red"]
        won = g["winner"] == g["blue"]
        st.advance_day(g["date"])
        X.append(st.features(g["blue"], g["red"], pb, pr))
        Y.append(1.0 if won else 0.0)
        D.append(g["date"])
        st.update(g["blue"], g["red"], pb, pr, won, g.get("league"), g.get("region"))
    return X, Y, D, st


def fit(X, Y, l2: float, cols=None) -> list[float]:
    """Newton-Raphson for L2 logistic regression (bias unpenalised)."""
    cols = cols or list(range(len(X[0])))
    n = len(cols)
    w = [0.0] * n
    for _ in range(60):
        grad = [0.0] * n
        H = [[0.0] * n for _ in range(n)]
        for x, y in zip(X, Y):
            z = sum(w[i] * x[cols[i]] for i in range(n))
            p = sigmoid(z)
            d = p - y
            s = p * (1 - p)
            for i in range(n):
                xi = x[cols[i]]
                grad[i] += d * xi
                for j in range(i, n):
                    H[i][j] += s * xi * x[cols[j]]
        for i in range(n):
            for j in range(i):
                H[i][j] = H[j][i]
            if cols[i] != 0:
                grad[i] += l2 * w[i]
                H[i][i] += l2
            H[i][i] += 1e-9
        step = solve(H, grad)
        w = [a - b for a, b in zip(w, step)]
        if max(abs(s) for s in step) < 1e-10:
            break
    return w


def solve(A, b):
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(M[r][c]))
        M[c], M[piv] = M[piv], M[c]
        for r in range(n):
            if r != c and M[c][c]:
                f = M[r][c] / M[c][c]
                for j in range(c, n + 1):
                    M[r][j] -= f * M[c][j]
    return [M[i][n] / M[i][i] for i in range(n)]


def predict(w, x, cols=None) -> float:
    cols = cols or list(range(len(x)))
    return sigmoid(sum(w[i] * x[cols[i]] for i in range(len(cols))))


def metrics(probs, ys) -> dict:
    n = len(ys)
    acc = sum((p >= 0.5) == (y == 1) for p, y in zip(probs, ys)) / n
    brier = sum((p - y) ** 2 for p, y in zip(probs, ys)) / n
    ll = -sum(math.log(max(p if y == 1 else 1 - p, 1e-12)) for p, y in zip(probs, ys)) / n
    return {"games": n, "accuracy": round(acc, 4), "brier": round(brier, 4), "log_loss": round(ll, 4)}


def calibration(probs, ys, bins=5) -> list[dict]:
    rows = sorted(zip(probs, ys))
    out = []
    size = len(rows) / bins
    for b in range(bins):
        chunk = rows[int(b * size): int((b + 1) * size)]
        if chunk:
            out.append({"bin": b + 1, "games": len(chunk),
                        "mean_predicted": round(sum(p for p, _ in chunk) / len(chunk), 4),
                        "observed_blue_win_rate": round(sum(y for _, y in chunk) / len(chunk), 4)})
    return out


def main() -> None:
    games = load_games()
    experiments = []
    best = None
    cache = {}
    for k in K_GRID:
        for hl in HALF_LIFE_GRID:
            X, Y, D, _ = build(games, k, hl)
            cache[(k, hl)] = (X, Y, D)
            fit_idx = [i for i, d in enumerate(D) if d < VAL]
            val_idx = [i for i, d in enumerate(D) if VAL <= d < CUT]
            Xf, Yf = [X[i] for i in fit_idx], [Y[i] for i in fit_idx]
            for l2 in L2_GRID:
                w = fit(Xf, Yf, l2)
                vm = metrics([predict(w, X[i]) for i in val_idx], [Y[i] for i in val_idx])
                experiments.append({"k": k, "half_life_days": hl, "l2": l2, "validation": vm})
                if best is None or vm["log_loss"] < best["validation"]["log_loss"]:
                    best = experiments[-1]
        print(f"K={k} done", file=sys.stderr)
    k, hl, l2 = best["k"], best["half_life_days"], best["l2"]
    X, Y, D = cache[(k, hl)]
    tr = [i for i, d in enumerate(D) if d < CUT]
    te = [i for i, d in enumerate(D) if d >= CUT]
    Xtr, Ytr = [X[i] for i in tr], [Y[i] for i in tr]
    Xte, Yte = [X[i] for i in te], [Y[i] for i in te]
    w = fit(Xtr, Ytr, l2)

    base_rate = sum(Ytr) / len(Ytr)
    base = metrics([base_rate] * len(Yte), Yte)
    elo_cols = [0, 1]
    w_elo = fit(Xtr, Ytr, l2, elo_cols)
    elo_only = metrics([predict(w_elo, x, elo_cols) for x in Xte], Yte)
    model_test = metrics([predict(w, x) for x in Xte], Yte)
    model_train = metrics([predict(w, x) for x in Xtr], Ytr)

    # v1 model (the seven original features) refitted with its own validation-selected hyper-parameters
    v1_best = None
    for k1 in [16, 24, 32, 40, 48, 64, 80, 96]:
        X1, Y1, D1, _ = build(games, k1, hl)
        f1 = [i for i, d in enumerate(D1) if d < VAL]
        v1 = [i for i, d in enumerate(D1) if VAL <= d < CUT]
        for l1 in [1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0]:
            w1 = fit([X1[i] for i in f1], [Y1[i] for i in f1], l1, list(range(7)))
            vm = metrics([predict(w1, X1[i], list(range(7))) for i in v1], [Y1[i] for i in v1])
            if v1_best is None or vm["log_loss"] < v1_best[0]["log_loss"]:
                v1_best = (vm, k1, l1)
        print(f"v1 K={k1} done", file=sys.stderr)
    _, k1, l1 = v1_best
    X1, Y1, D1, _ = build(games, k1, hl)
    tr1 = [i for i, d in enumerate(D1) if d < CUT]
    te1 = [i for i, d in enumerate(D1) if d >= CUT]
    w1 = fit([X1[i] for i in tr1], [Y1[i] for i in tr1], l1, list(range(7)))
    v1_test = metrics([predict(w1, X1[i], list(range(7))) for i in te1], [Y1[i] for i in te1])

    abl = {}
    all_cols = list(range(len(FEATURES)))
    variants = {
        "v1_features_only": list(range(7)),
        "no_draft_features": [0, 1],
        "no_matchup_synergy": [c for c in all_cols if c not in (5, 6)],
        "no_team_comfort": [c for c in all_cols if c not in (3, 4)],
        "without_head_to_head": [c for c in all_cols if c != 7],
        "without_recent_champ_strength": [c for c in all_cols if c != 8],
        "without_recent_form": [c for c in all_cols if c != 9],
        "without_experience": [c for c in all_cols if c != 10],
        "without_league_elo": [c for c in all_cols if c != 11],
        "without_strength_of_schedule": [c for c in all_cols if c != 12],
    }
    for name, cols in variants.items():
        wa = fit(Xtr, Ytr, l2, cols)
        abl[name] = metrics([predict(wa, x, cols) for x in Xte], Yte)

    train_dates = [D[i] for i in tr]
    test_dates = [D[i] for i in te]
    report = {
        "model_type": "L2-regularised logistic regression (pure Python, Newton-Raphson)",
        "model_version": "v2.1",
        "target": "blue side wins",
        "features": FEATURES,
        "split": {
            "train": {"from": min(train_dates), "to": max(train_dates), "games": len(tr)},
            "test": {"from": min(test_dates), "to": max(test_dates), "games": len(te)},
            "validation_for_tuning": {"from": VAL, "to": "2026-09-30"},
        },
        "hyperparameters": {"elo_k": k, "l2": l2, "half_life_days": hl, "form_window": FORM_WINDOW, "league_k": LEAGUE_K,
                            "selected_by": "lowest validation log-loss"},
        "weights": {f: round(v, 6) for f, v in zip(FEATURES, w)},
        "train_metrics": model_train,
        "test_metrics": model_test,
        "baselines_test": {
            "constant_train_blue_win_rate": {"blue_win_rate": round(base_rate, 4), **base},
            "side_plus_elo_only": elo_only,
            "v1_model": {"elo_k": k1, "l2": l1, **v1_test},
        },
        "ablations_test": abl,
        "calibration_test": calibration([predict(w, x) for x in Xte], Yte),
        "experiments": experiments,
    }
    runtime = {kk: report[kk] for kk in ("model_type", "model_version", "target", "features", "split", "hyperparameters",
                                          "weights", "train_metrics", "test_metrics", "baselines_test",
                                          "ablations_test", "calibration_test")}
    runtime["elo_start"] = 1500.0
    (ROOT / "data" / "win_model.json").write_text(json.dumps(runtime, indent=2) + "\n", encoding="utf-8")
    (ROOT / "data" / "model_report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({kk: runtime[kk] for kk in ("hyperparameters", "weights", "test_metrics", "baselines_test", "ablations_test")}, indent=2))


if __name__ == "__main__":
    main()
