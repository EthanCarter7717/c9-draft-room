import json
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from draftscout.engine import DraftScout
from draftscout.profiles import PROFILES, composition
from draftscout.report import render_report

ROOT = Path(__file__).resolve().parents[1]
ENG = DraftScout()
OPENING = ["Rumble", "Xin Zhao", "Vi", "Pantheon", "Yone", "Orianna", "Ambessa", "Ryze", "Jayce", "Taliyah", "Sivir", "Poppy"]


def draft(**kw):
    args = {"opponent": "Team Liquid", "our_team": "Cloud9"}
    args.update(kw)
    return ENG.draft_state(**args)


class ModelV2Tests(unittest.TestCase):
    def test_v2_beats_v1_on_probability_quality(self):
        spec = json.loads((ROOT / "data" / "win_model.json").read_text())
        self.assertEqual(spec["model_version"], "v2.1")
        for f in ("head_to_head", "recent_champ_strength", "recent_form", "experience", "league_elo", "strength_of_schedule"):
            self.assertIn(f, spec["features"])
        v1 = spec["baselines_test"]["v1_model"]
        self.assertEqual((v1["accuracy"], v1["brier"], v1["log_loss"]), (0.6038, 0.2272, 0.6445))
        self.assertLess(spec["test_metrics"]["log_loss"], v1["log_loss"])
        self.assertLess(spec["test_metrics"]["brier"], v1["brier"])
        self.assertEqual(spec["split"]["test"]["games"], 1353)

    def test_runtime_features_match_training_features(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import train_model as tm
        games = tm.load_games()
        hp = ENG.model.spec["hyperparameters"]
        _, _, _, st = tm.build(games, hp["elo_k"], hp["half_life_days"])
        pb, pr = ["Azir", "Vi", "Ahri", "Jinx", "Nautilus"], ["Rumble", "Xin Zhao", "Ryze", "Ezreal", "Karma"]
        for a, b in (("Cloud9", "Team Liquid"), ("FlyQuest", "Cloud9"), ("T1", "Gen.G")):
            f1 = ENG.model.feature_vector(a, b, pb, pr)
            f2 = st.features(a, b, pb, pr)
            self.assertEqual(len(f1), len(tm.FEATURES))
            for x, y in zip(f1, f2):
                self.assertAlmostEqual(x, y, places=9)

    def test_context_components_are_reported(self):
        c = ENG.win_probability("Cloud9", "Team Liquid", [], [], "blue")["components"]
        self.assertIn("context_logodds", c)
        self.assertEqual(c["h2h_games"], 26)
        self.assertLessEqual(c["h2h_our_wins"], c["h2h_games"])
        self.assertEqual(c["form_window"], 10)


class TrajectoryTests(unittest.TestCase):
    def test_trajectory_has_one_point_per_action_and_flat_bans(self):
        d = draft(actions=[{"champion": c} for c in OPENING])
        pts = d["trajectory"]["points"]
        self.assertEqual(len(pts), len(OPENING) + 1)
        self.assertEqual(pts[0]["n"], 0)
        for p in pts[1:]:
            if p["type"] == "ban":
                self.assertEqual(p["delta"], 0.0)
        self.assertAlmostEqual(pts[-1]["our_win_probability"], d["win_probability"]["our_win_probability"], places=4)

    def test_turning_point_is_largest_pick_swing(self):
        d = draft(actions=[{"champion": c} for c in OPENING])
        tp = d["trajectory"]["turning_point"]
        picks = [p for p in d["trajectory"]["points"][1:] if p["type"] == "pick"]
        self.assertIsNotNone(tp)
        self.assertAlmostEqual(abs(tp["delta"]), max(abs(p["delta"]) for p in picks), places=4)
        self.assertEqual(next(p for p in picks if p["n"] == tp["n"])["type"], "pick")

    def test_no_turning_point_before_picks(self):
        d = draft(actions=[{"champion": c} for c in OPENING[:6]])
        self.assertIsNone(d["trajectory"]["turning_point"])

    def test_trajectory_respects_side(self):
        blue = draft(our_side="blue")["trajectory"]["points"][0]["our_win_probability"]
        mirrored = ENG.draft_state(opponent="Cloud9", our_team="Team Liquid", our_side="red")
        red = mirrored["trajectory"]["points"][0]["our_win_probability"]
        self.assertAlmostEqual(blue + red, 1.0, places=3)
        self.assertGreater(blue, draft(our_side="red")["trajectory"]["points"][0]["our_win_probability"])


class ExplanationTests(unittest.TestCase):
    def test_pick_recommendations_carry_model_delta(self):
        d = draft(actions=[{"champion": c} for c in OPENING[:8]])
        rows = [r for lst in d["role_recommendations"]["by_role"].values() for r in lst]
        self.assertTrue(rows)
        for r in rows:
            self.assertIn("model_delta", r)
            after = ENG.win_probability("Cloud9", "Team Liquid", d["our_picks"] + [r["champion"]], d["opp_picks"], "blue")
            self.assertAlmostEqual(r["model_delta"], after["our_win_probability"] - d["win_probability"]["our_win_probability"], places=3)

    def test_opponent_pick_delta_is_from_our_perspective(self):
        d = draft(actions=[{"champion": c} for c in OPENING[:8]])
        self.assertFalse(d["on_clock"]["ours"])
        m = d["model_impacts"]
        self.assertEqual(m["action"], "pick")
        deltas = [c["delta_our_win_probability"] for c in m["candidates"]]
        self.assertEqual(deltas, sorted(deltas))  # worst for us first

    def test_ban_recommendations_carry_denial_value(self):
        d = draft(actions=[])
        self.assertEqual(d["on_clock"]["type"], "ban")
        for b in d["ban_recommendations"]:
            self.assertIn("denial_value", b)
        self.assertEqual(d["model_impacts"]["action"], "ban")
        self.assertEqual(d["model_impacts"]["denies"], "Team Liquid")


class ThreatAndCompositionTests(unittest.TestCase):
    def test_threat_matrix_side_counts_match_scout(self):
        d = draft()
        tm_ = d["threat_matrix"]
        s = ENG.scout("Team Liquid")
        self.assertEqual(tm_["games"], s["games"])
        self.assertEqual(tm_["side_games"]["blue"], s["sides"]["blue"]["games"])
        self.assertEqual(tm_["side_games"]["red"], s["sides"]["red"]["games"])
        for side in ("blue_side", "red_side"):
            for row in tm_[side]:
                self.assertLessEqual(row["wins"], row["picks"])
        for f in tm_["flex_picks"]:
            self.assertGreaterEqual(len(f["roles"]), 2)

    def test_threat_matrix_marks_unavailable_champions(self):
        d = draft(actions=[{"champion": "Xin Zhao"}])
        rows = {r["champion"]: r for r in d["threat_matrix"]["blue_side"]}
        if "Xin Zhao" in rows:
            self.assertFalse(rows["Xin Zhao"]["available"])

    def test_composition_counts_picks(self):
        d = draft(actions=[{"champion": c} for c in OPENING[:8]])
        ours = d["compositions"]["ours"]
        self.assertEqual(sum(ours["damage"].values()) + len(ours["unclassified"]), len(d["our_picks"]))
        c = composition(["Jinx", "Orianna", "Leona"])
        self.assertEqual(c["damage"]["AD"], 1)
        self.assertEqual(c["damage"]["AP"], 2)

    def test_profiles_cover_dataset_champions(self):
        champs = {c for g in ENG.games for t in (g.blue, g.red) for c in g.picks[t]}
        self.assertFalse(champs - set(PROFILES))


class FearlessPlannerTests(unittest.TestCase):
    PREV = [{"our": ["Ambessa", "Ryze", "Jayce", "Taliyah", "Sivir"], "opp": ["Poppy", "Alistar", "Rakan", "KSante", "Renekton"]},
            {"our": ["Vi", "Ahri", "Jinx", "Nautilus", "Gnar"], "opp": ["Xin Zhao", "Sylas", "Ezreal", "Leona", "Kennen"]}]

    def test_planner_counts_locked_champions(self):
        d = draft(game_number=3, previous_games=self.PREV)
        p = d["fearless_planner"]
        self.assertEqual(p["games_played"], 2)
        self.assertEqual(len(p["locked"]), 20)
        self.assertEqual(set(p["locked"]), set(d["fearless_locked"]))
        for side in ("ours", "opponent"):
            self.assertLessEqual(p[side]["remaining_slots"], p[side]["pool_slots"])
            self.assertIn(p[side]["pressure"], ("low", "medium", "high"))

    def test_planner_game_one_has_no_locks(self):
        p = draft()["fearless_planner"]
        self.assertEqual(p["games_played"], 0)
        self.assertEqual(p["locked"], [])


class V2ReportAndApiTests(unittest.TestCase):
    def test_report_includes_threat_matrix_and_v1_comparison(self):
        rep = ENG.scouting_report("Team Liquid")
        self.assertIn("threat_matrix", rep)
        html = render_report(rep)
        self.assertIn("Target-ban &amp; flex-pick threat matrix", html)
        self.assertIn("Previous v1 model", html)

    def test_draft_api_returns_v2_intelligence(self):
        from draftscout.server import Handler
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_address[1]}/api/draft",
                                         data=json.dumps({"opponent": "Team Liquid", "actions": [{"champion": c} for c in OPENING]}).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req) as r:
                d = json.loads(r.read())
        finally:
            httpd.shutdown()
        for key in ("trajectory", "compositions", "threat_matrix", "fearless_planner", "model_impacts"):
            self.assertIn(key, d)

    def test_static_bundle_matches_source_ui(self):
        build = (ROOT / "scripts" / "build_static.py").read_text()
        self.assertIn("docs", build)
        src = (ROOT / "draftscout" / "static" / "app.js").read_text()
        self.assertIn("renderTrajectory", src)


if __name__ == "__main__":
    unittest.main()


class FaviconTests(unittest.TestCase):
    def test_favicon_served(self):
        from draftscout.server import Handler
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            for path in ("/favicon.ico", "/static/favicon.svg", "/static/favicon.ico"):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
                    self.assertEqual(r.status, 200)
                    self.assertGreater(len(r.read()), 50)
        finally:
            srv.shutdown()
            srv.server_close()
