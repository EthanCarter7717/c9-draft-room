import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from draftscout.engine import DRAFT_ORDER, DraftScout

ENG = DraftScout()


class EngineTests(unittest.TestCase):
    def test_dataset_loaded(self):
        m = ENG.meta()
        self.assertGreater(m["games"], 20000)
        self.assertGreaterEqual(m["date_max"], "2026-12-01")
        self.assertIn("Cloud9", ENG.by_team)

    def test_scout_counts_are_consistent(self):
        s = ENG.scout("Team Liquid", since="2026-01-01")
        self.assertEqual(s["team"], "Team Liquid")
        self.assertGreater(s["games"], 20)
        for row in s["picks"]:
            self.assertLessEqual(row["count"], s["games"])
            self.assertLessEqual(row["wins"], row["count"])
        self.assertEqual(s["sides"]["blue"]["games"] + s["sides"]["red"]["games"], s["games"])
        self.assertIn("blue_side_picks", s)

    def test_partial_team_name_resolves(self):
        self.assertEqual(ENG.resolve_team("cloud9"), "Cloud9")

    def test_fearless_locks_previous_picks(self):
        prev = [{"our": ["Sion", "Jayce", "Ryze", "Miss Fortune", "Rakan"],
                 "opp": ["Rumble", "Vi", "Orianna", "Sivir", "Karma"]}]
        d = ENG.draft_state("Team Liquid", game_number=2, previous_games=prev, fearless=True)
        self.assertEqual(len(d["fearless_locked"]), 10)
        for c in d["fearless_locked"]:
            self.assertNotIn(c, d["available_champions"])
        recs = {r["champion"] for r in d["ban_recommendations"] + d["pick_recommendations"]}
        self.assertFalse(recs & set(d["fearless_locked"]))
        d2 = ENG.draft_state("Team Liquid", game_number=2, previous_games=prev, fearless=False)
        self.assertEqual(d2["fearless_locked"], [])
        self.assertIn("Ryze", d2["available_champions"])

    def test_draft_order_and_turns(self):
        self.assertEqual(len(DRAFT_ORDER), 20)
        d = ENG.draft_state("Team Liquid", our_side="blue")
        self.assertEqual(d["on_clock"]["team"], "Cloud9")
        self.assertEqual(d["on_clock"]["type"], "ban")
        first = d["ban_recommendations"][0]["champion"]
        d = ENG.draft_state("Team Liquid", our_side="blue", actions=[{"champion": first}])
        self.assertEqual(d["our_bans"], [first])
        self.assertEqual(d["on_clock"]["team"], "Team Liquid")
        self.assertNotIn(first, d["available_champions"])
        # red side: our first action is the second ban
        d = ENG.draft_state("Team Liquid", our_side="red", actions=[{"champion": first}])
        self.assertEqual(d["opp_bans"], [first])
        self.assertTrue(d["on_clock"]["ours"])

    def test_win_probability_moves_with_draft(self):
        base = ENG.draft_state("Team Liquid", our_side="blue")["win_probability"]["our_win_probability"]
        # actions: B ban, R ban, B ban, R ban, B ban, R ban, B pick
        acts = [{"champion": c} for c in ["Aatrox", "Ahri", "Akali", "Alistar", "Amumu", "Anivia", "Ambessa"]]
        after = ENG.draft_state("Team Liquid", our_side="blue", actions=acts)
        self.assertEqual(after["our_picks"], ["Ambessa"])
        p = after["win_probability"]["our_win_probability"]
        self.assertTrue(0 < p < 1)
        self.assertNotEqual(round(base, 4), round(p, 4))

    def test_insights_have_samples(self):
        ins = ENG.insights("Team Liquid", since="2026-01-01")
        self.assertGreaterEqual(len(ins), 4)
        for i in ins:
            self.assertGreater(i["sample"], 0)
            self.assertNotIn("first pick", i["title"].lower())

    def test_head_to_head(self):
        h = ENG.head_to_head("Cloud9", "Team Liquid")
        self.assertGreater(h["games"], 0)
        self.assertLessEqual(h["wins"], h["games"])


class ServerTests(unittest.TestCase):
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
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}") as r:
            return r.status, r.read()

    def test_pages_and_api(self):
        st, body = self.get("/")
        self.assertEqual(st, 200)
        self.assertIn(b"Draft Room", body)
        st, body = self.get("/static/app.js")
        self.assertEqual(st, 200)
        st, body = self.get("/api/meta")
        self.assertGreater(json.loads(body)["games"], 20000)
        st, body = self.get("/api/scout?team=FlyQuest")
        self.assertEqual(json.loads(body)["team"], "FlyQuest")
        st, body = self.get("/api/insights?opponent=FlyQuest")
        self.assertTrue(json.loads(body)["insights"])

    def test_draft_post(self):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/api/draft",
                                     data=json.dumps({"opponent": "FlyQuest", "game_number": 2,
                                                      "previous_games": [{"our": ["Azir"], "opp": ["Ahri"]}]}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            d = json.loads(r.read())
        self.assertEqual(sorted(d["fearless_locked"]), ["Ahri", "Azir"])


if __name__ == "__main__":
    unittest.main()
