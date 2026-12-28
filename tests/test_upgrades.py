
import json
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from http.server import ThreadingHTTPServer

from draftscout.engine import DraftScout
from draftscout.roles import ROLES

ENG = DraftScout()
ROOT = Path(__file__).resolve().parents[1]

# Blue bans x3 / red bans x3, then B pick, R pick, R pick -> next action is blue pick.
OPENING = ["Pantheon", "Yone", "Rumble", "Vi", "Varus", "Orianna", "Ambessa", "Xin Zhao", "Ryze"]


def draft(actions, **kw):
    return ENG.draft_state("Team Liquid", our_side="blue", actions=[{"champion": c} for c in actions], **kw)


class RoleTests(unittest.TestCase):
    def test_role_assignment_uses_frequency(self):
        a = ENG.roles.assign(["Ambessa"])
        self.assertEqual(a["by_role"]["Top"], "Ambessa")
        self.assertEqual(a["open_roles"], ["Jungle", "Mid", "Bot", "Support"])

    def test_flex_pick_is_assigned_jointly(self):
        # Poppy is played support, jungle and top; with a jungler already picked it should not take Jungle.
        a = ENG.roles.assign(["Vi", "Poppy"])
        self.assertEqual(a["by_role"]["Jungle"], "Vi")
        self.assertIn(a["assignments"][1]["role"], ["Support", "Top"])
        self.assertEqual(len(a["filled_roles"]), 2)

    def test_full_team_fills_all_roles(self):
        a = ENG.roles.assign(["Gnar", "Maokai", "Hwei", "Jinx", "Leona"])
        self.assertEqual(a["open_roles"], [])
        self.assertEqual([a["by_role"][r] for r in ROLES], ["Gnar", "Maokai", "Hwei", "Jinx", "Leona"])

    def test_draft_state_tracks_roles_for_both_sides(self):
        d = draft(OPENING)
        self.assertEqual(d["our_picks"], ["Ambessa"])
        self.assertEqual(d["opp_picks"], ["Xin Zhao", "Ryze"])
        self.assertEqual(d["roles"]["ours"]["filled_roles"], ["Top"])
        self.assertEqual(d["roles"]["opponent"]["filled_roles"], ["Jungle", "Mid"])
        self.assertEqual(d["on_clock"]["type"], "pick")
        self.assertTrue(d["on_clock"]["ours"])

    def test_recommendations_only_target_open_roles(self):
        d = draft(OPENING)
        rr = d["role_recommendations"]
        open_roles = set(d["roles"]["ours"]["open_roles"])
        self.assertEqual(set(rr["by_role"]), open_roles)
        self.assertTrue(rr["recommendations"])
        for row in rr["recommendations"]:
            self.assertIn(row["role"], open_roles)
            self.assertTrue(set(row["fits_open_roles"]) <= open_roles)
            self.assertNotIn(row["champion"], d["our_picks"] + d["opp_picks"] + d["our_bans"] + d["opp_bans"])
        for role, rows in rr["by_role"].items():
            for row in rows:
                self.assertIn(role, row["fits_open_roles"])
        # flat list is the role-aware ranking
        self.assertEqual(d["pick_recommendations"][0]["champion"], rr["recommendations"][0]["champion"])

    def test_recommendations_respect_fearless_locks(self):
        prev = [{"our": ["Jarvan IV", "Taliyah"], "opp": ["Poppy", "Wukong"]}]
        d = draft(OPENING, game_number=2, previous_games=prev, fearless=True)
        recs = {r["champion"] for r in d["role_recommendations"]["recommendations"]}
        for rows in d["role_recommendations"]["by_role"].values():
            recs |= {r["champion"] for r in rows}
        self.assertFalse(recs & set(d["fearless_locked"]))

    def test_matchup_and_synergy_evidence(self):
        d = draft(OPENING)
        rr = d["role_recommendations"]
        rows = [r for rows in rr["by_role"].values() for r in rows]
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual({m["enemy"] for m in row["matchups"]}, set(d["opp_picks"]))
            self.assertEqual({s["ally"] for s in row["synergies"]}, set(d["our_picks"]))
            for m in row["matchups"]:
                self.assertLessEqual(m["wins"], m["games"])
                self.assertLessEqual(m["lane_wins"], m["lane_games"])
                self.assertLessEqual(m["lane_games"], m["games"])
            for s in row["synergies"]:
                self.assertLessEqual(s["wins"], s["games"])
            for key in ("comfort", "meta", "counter", "synergy"):
                self.assertIn(key, row["components"])
            self.assertTrue(row["reason"])
        jungle = rr["by_role"]["Jungle"]
        self.assertTrue(any(m["same_role"] and m["enemy"] == "Xin Zhao" for r in jungle for m in r["matchups"]))
        self.assertTrue(any(r["is_counter_pick"] for r in jungle))

    def test_counter_signal_changes_with_enemy_picks(self):
        a = draft(OPENING)["role_recommendations"]["by_role"]["Jungle"]
        b = draft(["Pantheon", "Yone", "Rumble", "Vi", "Varus", "Orianna", "Ambessa", "Lee Sin", "Ahri"])["role_recommendations"]["by_role"]["Jungle"]
        self.assertTrue(a and b)
        ea = {m["enemy"] for r in a for m in r["matchups"]}
        eb = {m["enemy"] for r in b for m in r["matchups"]}
        self.assertNotEqual(ea, eb)

    def test_opponent_role_recommendations(self):
        d = draft(OPENING)
        rr = d["opponent_role_recommendations"]
        self.assertEqual(rr["open_roles"], d["roles"]["opponent"]["open_roles"])


class ModelTests(unittest.TestCase):
    def test_model_file_has_chronological_validation(self):
        spec = json.loads((ROOT / "data" / "win_model.json").read_text())
        self.assertLessEqual(spec["split"]["train"]["to"], "2026-09-30")
        self.assertGreaterEqual(spec["split"]["test"]["from"], "2026-10-01")
        self.assertEqual(spec["split"]["train"]["games"] + spec["split"]["test"]["games"], 26912)
        tm = spec["test_metrics"]
        base = spec["baselines_test"]["constant_train_blue_win_rate"]
        elo = spec["baselines_test"]["side_plus_elo_only"]
        self.assertLess(tm["brier"], base["brier"])
        self.assertLess(tm["log_loss"], base["log_loss"])
        self.assertLess(tm["log_loss"], elo["log_loss"])
        self.assertGreater(tm["accuracy"], base["accuracy"])

    def test_training_script_is_reproducible(self):
        before = (ROOT / "data" / "win_model.json").read_text()
        subprocess.run([sys.executable, str(ROOT / "scripts" / "train_model.py")], check=True,
                       cwd=ROOT, stdout=subprocess.DEVNULL)
        self.assertEqual(before, (ROOT / "data" / "win_model.json").read_text())

    def test_prediction_is_probability_and_side_aware(self):
        b = ENG.win_probability("Cloud9", "Team Liquid", [], [], "blue")
        r = ENG.win_probability("Cloud9", "Team Liquid", [], [], "red")
        self.assertTrue(0 < b["our_win_probability"] < 1)
        self.assertGreater(b["our_win_probability"], r["our_win_probability"])
        self.assertTrue(b["model"]["trained"])
        self.assertNotIn("Heuristic", b["note"])

    def test_prediction_symmetry(self):
        a = ENG.win_probability("Cloud9", "FlyQuest", ["Ambessa", "Vi"], ["Rumble"], "blue")["our_win_probability"]
        b = ENG.win_probability("FlyQuest", "Cloud9", ["Rumble"], ["Ambessa", "Vi"], "red")["our_win_probability"]
        self.assertAlmostEqual(a + b, 1.0, places=3)

    def test_stronger_draft_raises_probability(self):
        base = ENG.win_probability("Cloud9", "Team Liquid", [], [], "blue")["our_win_probability"]
        d = draft(OPENING)["win_probability"]["our_win_probability"]
        self.assertNotEqual(round(base, 4), round(d, 4))


class ReportTests(unittest.TestCase):
    def test_report_data(self):
        rep = ENG.scouting_report("Team Liquid")
        self.assertEqual(rep["our_team"], "Cloud9")
        self.assertEqual(rep["opponent"], "Team Liquid")
        self.assertTrue(rep["priority_bans"])
        self.assertEqual([r["role"] for r in rep["role_comparison"]], ROLES)
        self.assertEqual([r["role"] for r in rep["fearless"]["pressure"]], ROLES)
        for row in rep["fearless"]["pressure"]:
            for side in ("ours", "opponent"):
                for b in ("2", "3", "4+"):
                    v = row[side]["availability"][b]["share_available"]
                    if v is not None:
                        self.assertTrue(0 <= v <= 1)
        self.assertIn("test_metrics", rep["model_validation"])


class NewEndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from draftscout.server import Handler
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.httpd.server_address[1]
        cls.t = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.t.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def get(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}") as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_report_page(self):
        st, body = self.get("/report?opponent=Team%20Liquid&team=Cloud9")
        self.assertEqual(st, 200)
        text = body.decode()
        for needle in ("Pre-Match Scouting Report", "Cloud9", "Team Liquid", "Priority bans",
                       "Fearless series", "Role-by-role", "Head-to-head", "@media print", "Brier"):
            self.assertIn(needle, text)
        st, _ = self.get("/report?opponent=DefinitelyNotATeam123")
        self.assertEqual(st, 404)

    def test_report_api_and_model_api(self):
        st, body = self.get("/api/report?opponent=FlyQuest")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(body)["opponent"], "FlyQuest")
        st, body = self.get("/api/model")
        self.assertEqual(st, 200)
        self.assertIn("test_metrics", json.loads(body))

    def test_draft_api_returns_roles(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/draft",
                                     data=json.dumps({"opponent": "FlyQuest",
                                                      "actions": [{"champion": c} for c in OPENING]}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            d = json.loads(r.read())
        self.assertIn("roles", d)
        self.assertIn("role_recommendations", d)
        self.assertTrue(d["win_probability"]["model"]["trained"])


if __name__ == "__main__":
    unittest.main()
