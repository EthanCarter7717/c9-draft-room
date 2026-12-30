# Demo script: C9 Draft Room (target length 2:30, hard limit 3:00)

Record at 1440x900 or larger. Start the app with `python3 -m draftscout.server --port 8000`. Opponent: **Team Liquid**. Our team: **Cloud9**.

Deep links for clean takes:
- Board mid-draft: `/?tab=board&actions=Pantheon,Yone,Rumble,Vi,Varus,Orianna,Ambessa,Xin Zhao,Ryze`
- Game 3 with Fearless locks: `/?tab=board&game=3&prev1=Ambessa|Taliyah|Jarvan IV|Ashe|Rakan;Rumble|Xin Zhao|Ryze|Ezreal|Rakan&prev2=Gnar|Wukong|Orianna|Jhin|Nautilus;Renekton|Vi|Ahri|Lucian|Nami`
- Report: `/report?opponent=Team%20Liquid&team=Cloud9`

| Time | Screen | Narration |
|---|---|---|
| 0:00-0:15 | Opponent tendencies, Team Liquid loaded | "Cloud9 coaches asked what repeats for an opponent and how Fearless changes it. C9 Draft Room answers both from 26,912 pro games, offline, with the sample size behind every claim." |
| 0:15-0:35 | Scroll insights, role pools, ban tables | "For Team Liquid: Rumble is their most common pick, 26 of 177 games. Opponents ban Varus against them most. Each insight shows its sample." |
| 0:35-0:55 | Fearless series tab | "Across a Fearless series their game-1 staple Rumble drops from 22% of game 1s to 10% later, and games 3-5 are where they slip to 51%." |
| 0:55-1:30 | Draft board mid-draft (deep link) | "On the draft board we track the 20-action order and Fearless locks. The Roles panel shows Cloud9 has filled Top with Ambessa, while Liquid has Jungle and Mid. Suggestions are grouped by our open roles. Each one combines our comfort, recent-patch meta, lane counter record against their picks, and synergy with our picks, with counts like 'lane vs Xin Zhao: 358/709 wins'." Click **Use** on one suggestion. |
| 1:30-1:45 | Same board, win probability panel, then scroll to the trajectory, composition, threat matrix and Fearless planner | "Below the board, v2 charts how our win probability moved after every action and marks the draft turning point. Each suggestion shows the model's change in our win probability. The threat matrix shows Liquid's signature picks on blue and red side and their flex picks, the composition panel shows damage mix and power curve, and the Fearless planner shows which signature champions are already exhausted." |
| 1:30-1:45 | Same board, win probability panel | "The live win probability is a trained logistic regression, not a hand-tuned formula. It updates as picks land and breaks down Elo, side and draft contributions." |
| 1:45-2:05 | Model validation tab | "We validated it chronologically: trained on 25,559 games through September 2026, tested on 1,353 later games from October to December. Out-of-sample accuracy 61.1%, Brier 0.2254, log-loss 0.6407 (v1: 60.4%, 0.2272, 0.6445), better than Elo-only and constant baselines. We show the ablations and calibration too." |
| 2:05-2:25 | Pre-match report, scroll, then print preview | "One click produces a printable pre-match dossier: executive summary, priority bans, Fearless pool pressure by role for games 2-5, role-by-role pools, and head-to-head. It prints cleanly to PDF for the team meeting." |
| 2:25-2:30 | Back to board | "C9 Draft Room: evidence-backed draft prep for every game of a Fearless series." |

## Judging criteria coverage

- **Technological implementation**: role inference by maximum-likelihood assignment, matchup/synergy statistics, walk-forward features, pure-Python L2 logistic regression with chronological validation, 28 automated tests. Mention the JetBrains tool used (PyCharm / Junie) and show it briefly if recorded.
- **Design**: coach-facing tabs, role panel, grouped recommendations with evidence, print layout.
- **Potential impact**: replaces manual spreadsheet prep before a series and supports live drafting.
- **Quality of idea**: Fearless-aware locks plus role-aware counter-pick logic and an honestly validated probability.
- **Presentation**: keep under 2:30, show real numbers, end on the report.
