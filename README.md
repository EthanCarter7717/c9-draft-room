# C9 Draft Room: Fearless-aware League of Legends draft scouting

A coaching tool for the **Cloud9 x JetBrains: Sky's The Limit Hackathon 2026**, Category 2 (LoL): Macro Scouting & Draft Management System.

It turns 26,912 professional games (2025-01-11 to 2026-12-19) into pre-match and live draft prep for Cloud9 coaches. It runs offline, uses only the Python standard library, and needs no API keys.

**[Try the live demo](https://ethancarter7717.github.io/c9-draft-room/)** in your browser, with no installation.

## What it does

| View | Answers |
|---|---|
| **Opponent tendencies** | What pick/ban tendencies repeat for this opponent? Most-picked champions with win rates and roles, bans targeted at them, their own bans, role pools, blue-side picks, recent series with full drafts, and plain-language coaching insights with sample sizes. |
| **Fearless series** | How does the opponent's draft change in games 2-5? Win rates and pick patterns for game 1, game 2 and games 3+, and the champions they fall back on later. |
| **Draft board** | The standard 20-action draft with Fearless locks from earlier games. Shows which of the five roles each side has filled, **role-aware pick and counter-pick suggestions** for the roles still open, ban suggestions, and a **live win probability from a trained model**. |
| **Head-to-head** | Cloud9 vs opponent history with full drafts. |
| **Model validation** | The out-of-sample test of the win-probability model, next to baselines, ablations, calibration and fitted weights. |
| **Pre-match report** (`/report`) | A one-click, print-ready **Pre-Match Scouting Report** for Cloud9 vs the opponent: executive summary, priority bans, Fearless games 2-5 pool pressure by role, role-by-role champion pools, opening pick ideas, head-to-head, and model validation. Use *Print / Save as PDF*. |

## Quickstart

Requirements: Python 3.10+. No third-party packages, no network.

~~~bash
python3 -m draftscout.server --port 8000
# open http://127.0.0.1:8000
# printable report: http://127.0.0.1:8000/report?opponent=Team%20Liquid&team=Cloud9
~~~

Tests:

~~~bash
python3 -m unittest discover -s tests -v
~~~

Refit and re-validate the win model (rewrites `data/win_model.json` and `data/model_report.json` deterministically):

~~~bash
python3 scripts/train_model.py
~~~

Rebuild the compact dataset from fresh parquet snapshots (only needed for new data):

~~~bash
uvx --with pandas --with pyarrow python scripts/prepare_data.py
~~~

## Browser-only demo for static hosting

The `docs/` directory contains a static version that runs the same Python engine in the visitor's browser using Pyodide 0.27.7, loaded from jsDelivr. It can be served by any static host, including GitHub Pages from the `/docs` folder. Unlike the local server, the first load of this version requires an internet connection.

Rebuild it after changing the application or data:

~~~bash
python3 scripts/build_static.py
~~~

Serve it locally (open through HTTP, not as a file):

~~~bash
python3 -m http.server 8080 --directory docs --bind 127.0.0.1
~~~

## Architecture

~~~
data/games.json.gz        26,912 pro games: picks (stored in role order), bans, sides, patch, game number, result
data/win_model.json       fitted logistic-regression weights + validation metrics
scripts/prepare_data.py   GPTilt parquet -> data/games.json.gz
scripts/train_model.py    walk-forward features, chronological train/validation/test, L2 logistic regression (Newton-Raphson)
draftscout/roles.py       champion-to-role distributions; infers which roles each side has filled
draftscout/model.py       runtime win model: rebuilds walk-forward Elo/champion/matchup/synergy stats, predicts partial drafts
draftscout/engine.py      scouting, Fearless profiles, head-to-head, draft state, role-aware recommendations, dossier data
draftscout/report.py      server-rendered printable report HTML with @media print styles
draftscout/server.py      stdlib HTTP server: /, /report, /api/{meta,teams,scout,insights,h2h,draft,report,model}
draftscout/static/        single-page coach UI (vanilla JS/CSS)
tests/                    engine, role, model, report and HTTP tests
~~~

## Role-aware pick and counter-pick recommendations

Picks in the source data are stored in role order (Top, Jungle, Mid, Bot, Support), which gives a champion-to-role frequency distribution. During a live draft, picks arrive in draft order, so the app infers each side's filled roles by assigning its picks to distinct roles with maximum likelihood under that distribution. Flex picks (for example Poppy jungle/support/top) are resolved jointly with the other picks.

For each role our side still has open, available champions that can play that role are ranked by a weighted blend of:

- **Comfort**: our team's pick rate and shrunk win rate on the champion.
- **Meta**: the champion's presence and win rate on the three most recent patches.
- **Counter**: the historical win rate of the champion against each enemy champion already picked; lane matchups (same role) get extra weight.
- **Synergy**: the historical win rate of the champion together with each allied champion already picked.

Every row shows its evidence with sample sizes, for example `comfort 17/182 · 59%`, `meta 176 picks · 57%`, `lane vs Xin Zhao 225/455`, `with allies 204/418`. Banned, picked and Fearless-locked champions are excluded. When the opponent is on a pick, the same logic shows their likely picks for their open roles.

## Win-probability model

The live win probability comes from an L2-regularised logistic regression trained in pure Python. Features are computed **walk-forward**, using only games played before each game:

| Feature | Meaning |
|---|---|
| bias | blue-side intercept |
| elo | logit of blue win expectancy from Elo ratings (K=64) |
| champ_strength | champion win rates of blue picks minus red picks |
| team_comfort, comfort_games | each team's history on its picked champions |
| matchup | historical win rates of blue picks against red picks (all pairs) |
| synergy | historical win rates of allied pairs, blue minus red |

Partial drafts are handled naturally because the draft features are sums over the picks made so far.

**Chronological split.** Hyper-parameters (Elo K, L2) were chosen by validation log-loss on 2026-07-01 to 2026-09-30, with the fit using only earlier games. The final model was trained on **25,559 games from 2025-01-11 to 2026-09-30** and evaluated out-of-sample on **1,353 games from 2026-10-01 to 2026-12-19**.

| Evaluated on the test period | Accuracy | Brier | Log-loss |
|---|---|---|---|
| **Full model (side + Elo + draft)** | **60.4%** | **0.2272** | **0.6445** |
| Baseline: side + Elo only | 59.8% | 0.2301 | 0.6508 |
| Baseline: constant (train blue win rate 52.9%) | 54.9% | 0.2480 | 0.6891 |
| Ablation: without matchup and synergy | 60.6% | 0.2273 | 0.6446 |
| Ablation: without team comfort | 61.0% | 0.2284 | 0.6472 |

Lower Brier and log-loss are better. The draft features improve probability quality over Elo alone. Within the draft features, team comfort carries most of the gain, and matchup/synergy add little on this test period. Accuracy is modest because pro game outcomes are noisy. Treat the number as a guide for draft discussion, not a prediction guarantee. Calibration on the test period is shown in the Model validation tab.

Note: Elo is computed across all leagues in the dataset, including regional and academy leagues, so ratings are not directly comparable across regions. The UI shows both teams' Elo next to the probability.

## JetBrains Tools Used

**JetBrains PyCharm Community Edition 2025.2.6.5** (build PC-252.28539.186), the latest Community Edition release listed by the JetBrains releases API on 2026-12-17. The Linux tarball was downloaded from `https://download.jetbrains.com/python/pycharm-community-2025.2.6.5.tar.gz` and kept outside this repository.

How it was used:

- **Project setup.** The repository is a PyCharm project: `.idea/hackathon-entry.iml` (Python module), `.idea/modules.xml`, `.idea/misc.xml` (project SDK `Python 3.13`), and `.idea/inspectionProfiles/Project_Default.xml`.
- **Run configurations** in `.idea/runConfigurations/`:
  - `C9 Draft Room Server`: `python3 -m draftscout.server --port 8000`
  - `All Tests`: `python3 -m unittest discover -s tests -v`
  - `Train Win Model`: `python3 scripts/train_model.py`

  The **All Tests** configuration was run from the PyCharm IDE and finished with `Ran 28 tests ... OK` (see `screenshots/pycharm_tests.png`; `screenshots/pycharm_project.png` shows the project open in PyCharm).
- **Headless code inspection** with PyCharm's bundled `bin/inspect.sh`, using the Project Default profile:

  ```bash
  inspect.sh /workspace/hackathon-entry .idea/inspectionProfiles/Project_Default.xml /tmp/pycharm-inspect -v1
  ```

Inspection results and fixes:

| Pass | Findings |
|---|---|
| First pass, no Python interpreter configured | 181: 10 "No Python interpreter configured", 49 type-hint warnings (mostly `X \| None` and `dict[...]`, which need Python 3.9+), 4 unused locals, 1 method-may-be-static warning, plus naming, spelling, grammar and Markdown-table notices |
| After configuring the Python 3.13 SDK | 115: interpreter warnings gone; type-hint warnings down to 7; type checker then reported an incorrect return annotation on `_role_pool_counts` and an unused import |
| Final pass, after fixes | 106 |

Fixes made from the inspection output (all 28 tests still pass):

- Removed the unused import `from typing import Iterable` in `draftscout/engine.py`.
- Removed unused local variables `comfort_lost` (`draftscout/engine.py`), `pre_cols` (`scripts/train_model.py`) and `tier` (`scripts/prepare_data.py`).
- Renamed the unused `since` parameter of `DraftScout.win_probability` to `_since`. The only caller passes it positionally.
- Marked `DraftScout._ban_reason`, which does not use `self`, as a `@staticmethod`.
- Corrected the return annotation of `DraftScout._role_pool_counts` from `dict[str, Counter]` to `dict[str, dict[str, Counter]]`, which cleared several follow-on type-checker warnings.
- Added `import urllib.error` in `tests/test_upgrades.py`, which uses `urllib.error.HTTPError`.

What remains (106) is intentionally left as is: 54 spelling notices on champion names, identifiers and product names (for example "Leaguepedia", "Devpost", "logodds"); 22 PEP 8 naming notices on conventional matrix names (`X`, `Y`, `Xtr`) and on `do_GET`/`do_POST`, which `http.server` requires; 7 type-checker notices that are false positives from untyped dicts, `gzip.open` and `ThreadingHTTPServer`; 7 "type alias" notices pointing at the loop index `i` in `enumerate(...)`; 5 lambda-parameter shadowing notices; 5 Markdown table-formatting notices; 4 grammar notices ("hyper-parameters", and ".." in a docstring range); 1 inconsistent-return notice on a bare `return` in the HTTP handler; and 1 unresolved reference to pandas `iloc`.

## Data

`data/games.json.gz` is derived from the GPTilt `lol-esports-matches` dataset (Leaguepedia), CC BY-SA 3.0: https://huggingface.co/datasets/gptilt/lol-esports-matches. The official GRID data is optional for this category and is not required.

Champion picks are stored in role order, not draft order, so the app does not claim draft-order "first pick" statistics.

## License

Code: MIT (see `LICENSE`). Data files remain CC BY-SA 3.0 (see `data/LICENSE`).
