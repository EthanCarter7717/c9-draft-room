import html
import re
import unittest
from pathlib import Path

from draftscout.engine import DraftScout
from draftscout.report import render_report

ENG = DraftScout()
ROOT = Path(__file__).resolve().parents[1]
DUPLICATE = re.compile(r"\b([\w']+)\s+\1\b", re.IGNORECASE)


class PolishTests(unittest.TestCase):
    def test_insights_have_no_duplicated_adjacent_words(self):
        teams = [t["team"] for t in ENG.teams(limit=10)]
        if "Team Liquid" not in teams:
            teams.append("Team Liquid")
        for team in teams:
            for since in (None, "2026-01-01"):
                for insight in ENG.insights(team, our_team="Cloud9", since=since):
                    for field in ("title", "detail"):
                        with self.subTest(team=team, since=since, field=field, text=insight[field]):
                            self.assertIsNone(DUPLICATE.search(insight[field]))

        report = ENG.scouting_report("Team Liquid", our_team="Cloud9")
        h2h = next(i for i in report["insights"] if i.get("kind") == "h2h")
        self.assertEqual(
            h2h["detail"],
            "Cloud9 won 14/26 games against Team Liquid in the sample. "
            "Team Liquid's most picked champion in those games: Rumble (6x).",
        )
        rendered = html.unescape(render_report(report))
        self.assertIn(h2h["detail"], rendered)
        for insight in report["insights"]:
            self.assertIsNone(DUPLICATE.search(insight["detail"]))

    def test_calibration_table_has_headers_for_all_columns(self):
        js = (ROOT / "draftscout" / "static" / "app.js").read_text(encoding="utf-8")
        block = js.split('table($("#modelCal"), m.calibration_test, [', 1)[1].split("]);", 1)[0]
        labels = re.findall(r'label:\s*"([^"]*)"', block)
        self.assertEqual(labels, ["Quintile", "Games", "Mean predicted", "Observed blue win rate"])
