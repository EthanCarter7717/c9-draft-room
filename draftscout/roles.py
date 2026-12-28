"""Role inference for partially completed drafts.

Champion picks in the source data are stored in role order (Top, Jungle, Mid, Bot, Support), which
gives a champion-to-role frequency distribution. During a live draft, picks arrive in draft order, so
the roles a side has already filled are inferred by assigning its picks to distinct roles with the
maximum total log-likelihood under that distribution (exhaustive over <= 5 picks x 5 roles).
"""
from __future__ import annotations

import itertools
import math
from collections import Counter, defaultdict

ROLES = ["Top", "Jungle", "Mid", "Bot", "Support"]


class RoleModel:
    def __init__(self, games):
        counts: dict[str, Counter] = defaultdict(Counter)
        for g in games:
            for team in (g.blue, g.red):
                for i, c in enumerate(g.picks[team]):
                    counts[c][ROLES[i]] += 1
        self.counts = {c: dict(v) for c, v in counts.items()}
        self.totals = {c: sum(v.values()) for c, v in counts.items()}

    def distribution(self, champ: str) -> dict[str, float]:
        tot = self.totals.get(champ, 0)
        if not tot:
            return {r: 1 / len(ROLES) for r in ROLES}
        return {r: self.counts[champ].get(r, 0) / tot for r in ROLES}

    def primary(self, champ: str) -> str | None:
        c = self.counts.get(champ)
        return max(c, key=c.get) if c else None

    def viable_roles(self, champ: str, min_share: float = 0.15, min_games: int = 3) -> list[str]:
        c = self.counts.get(champ)
        if not c:
            return list(ROLES)
        tot = sum(c.values())
        out = [r for r in ROLES if c.get(r, 0) >= min_games and c.get(r, 0) / tot >= min_share]
        return out or [max(c, key=c.get)]

    def _logp(self, champ: str, role: str) -> float:
        tot = self.totals.get(champ, 0)
        n = self.counts.get(champ, {}).get(role, 0)
        return math.log((n + 0.5) / (tot + 0.5 * len(ROLES)))

    def assign(self, picks: list[str]) -> dict:
        """Assign picks to distinct roles. Returns champion->role, role->champion, filled/open roles."""
        picks = list(picks)[: len(ROLES)]
        best_score, best = None, ()
        if picks:
            for roles in itertools.permutations(ROLES, len(picks)):
                s = sum(self._logp(c, r) for c, r in zip(picks, roles))
                if best_score is None or s > best_score:
                    best_score, best = s, roles
        champ_role = {c: r for c, r in zip(picks, best)}
        role_champ = {r: c for c, r in champ_role.items()}
        filled = [r for r in ROLES if r in role_champ]
        return {
            "assignments": [{"champion": c, "role": champ_role[c],
                             "role_share": round(self.distribution(c)[champ_role[c]], 3)} for c in picks],
            "by_role": {r: role_champ.get(r) for r in ROLES},
            "filled_roles": filled,
            "open_roles": [r for r in ROLES if r not in role_champ],
        }
