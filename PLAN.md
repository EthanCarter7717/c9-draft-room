# Plan: Cloud9 x JetBrains "Sky's The Limit" Hackathon 2026

## Competition
- Page: https://cloud9.devpost.com/
- Rules: https://cloud9.devpost.com/rules · Submission specifics: https://cloud9.devpost.com/details/submission-specifics
- Deadline: **January 12, 2027, 11:00 AM PT (UTC-8)**
- Prizes: $25,000 cash total. Each of 3 categories: Best $6,000, Runner-up $2,000. Bonus "Best AI-Powered Workflow Story": $1,000.
- Eligibility: adults, "all countries/territories, excluding standard exceptions" (Brazil, Quebec, Russia, Crimea, Cuba, Iran, North Korea, OFAC-sanctioned places). Individuals allowed.
- Required: project built with at least one JetBrains tool (PyCharm, IntelliJ, WebStorm, Rider, DataGrip, JetBrains Air, or Junie). Other editors may be used alongside.
- Registered: about 6,600.

## Target track
**Category 2 (LoL): Macro Scouting & Draft Management System**, combining both featured blueprints: automated draft-tendency scouting and a Fearless-ready draft organizer. Also submit the bonus AI-workflow story if the JetBrains tooling work is documented.

## Why this concept can win
Judges are Cloud9 coaches and staff. They asked for tools that answer:
- "What pick/ban tendencies repeat most often for this opponent?"
- "How does the opponent's draft strategy shift in a Fearless Draft Game 3, 4, or 5 scenario?"
- Stretch goals: data-backed "how to win" counter-strategies, and live predicted win rate as the draft progresses.

C9 Draft Room answers all four, shows sample sizes next to every claim, and runs offline with no keys.

## Architecture
- `scripts/prepare_data.py`: GPTilt parquet -> compact `data/games.json.gz` (stdlib runtime).
- `draftscout/engine.py`: scouting, Fearless profile, head-to-head, draft state, recommendations, win probability, insights.
- `draftscout/server.py`: stdlib HTTP server + JSON API (`/api/meta`, `/api/teams`, `/api/scout`, `/api/insights`, `/api/h2h`, `/api/draft`).
- `draftscout/static/`: single-page coach UI (vanilla JS/CSS).
- `tests/test_engine.py`: engine + HTTP tests.

## Judging checklist
- [ ] Technological Implementation: built/edited in a JetBrains IDE; commit `.idea/` as evidence; non-trivial working logic. **Needs JetBrains step.**
- [x] Design: complete coach-facing UI, four views, readable tables.
- [x] Potential Impact: specific user (Cloud9 LoL coaches), replaces spreadsheet draft prep.
- [x] Quality of Idea: Fearless-aware locks + evidence-backed recommendations.
- [ ] Presentation: <=3 min public YouTube demo. **To record.**
- [ ] Public repo with OSI license at root. MIT added; **repo not yet published.**
- [ ] Methodology write-up and tooling explanation. Draft in README; expand before submission.

## Submission deliverables
1. Public GitHub repo with LICENSE (MIT) and README setup steps.
2. Working project: repo with install/run steps (local web app), optionally a hosted demo.
3. Text description: features + which JetBrains tools were used and for what.
4. Methodology write-up.
5. Demo video, up to 3 minutes, public on YouTube.
6. Optional bonus: AI-powered workflow story.

## Remaining work
1. User registers on Devpost (https://cloud9.devpost.com/) and claims the free JetBrains trial codes, or installs free PyCharm/IntelliJ Community.
2. Do a development pass inside PyCharm, commit `.idea/`, and write the tooling explanation.
3. Improvements: role-aware pick suggestions (avoid double-filling a role), exportable pre-match scouting report (printable), patch filter presets, backtest of the win-probability heuristic on held-out games.
4. Record demo, publish repo, submit before Jan 12, 2027 11:00 AM PT.
