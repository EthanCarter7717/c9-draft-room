# Devpost submission draft: C9 Draft Room

**Tagline:** Fearless-aware draft scouting for Cloud9 coaches, with role-aware counter-pick suggestions, a chronologically validated win-probability model, a draft win-probability trajectory, and a one-click printable pre-match report.

**Category:** Category 2 (LoL): Macro Scouting & Draft Management System

## What's new in v2

- **Stronger win model (v2.1), same honest validation.** Added walk-forward head-to-head, recent champion strength (14-day half-life), 10-game recent form, team experience, **cross-league Elo**, and **strength of schedule**. On the same 1,353 unseen games (2026-10-01 to 2026-12-19): accuracy **62.2%** (was 60.4%), Brier **0.2218** (was 0.2272), log-loss **0.6321** (was 0.6445). Hyper-parameters and features were selected strictly on the Jul–Sep validation window only.
- **Draft win-probability trajectory** with the **Draft turning point**, the pick that moved the probability most.
- **Explainable recommendations:** each pick suggestion shows the model's change in our win probability; ban suggestions show a denial value.
- **Opponent target-ban & flex-pick threat matrix**, split by blue and red side, also in the printable report.
- **Team composition breakdown:** damage mix, power curve and draft traits from curated champion tags.
- **Fearless series planner:** champion exhaustion and pool pressure by role for games 2-5.
- **50 automated tests** (was 30), and a PyCharm HTTP Client file `api-checks.http`.

## Inspiration

Cloud9's coaches asked two questions: what pick/ban tendencies repeat for an opponent, and how does an opponent's draft strategy shift in Fearless games 3, 4 and 5? They also listed stretch goals: data-backed counter-strategies and a live predicted win rate as the draft progresses. We built one tool that answers all four, and we show the sample size behind every claim.

## What it does

- **Opponent tendencies:** most-picked champions with win rates and roles, bans targeted at the opponent, their own bans, role pools, blue-side picks, recent series with full drafts, and plain-language coaching insights.
- **Fearless series view:** win rates and pick patterns for game 1, game 2 and games 3+, plus later-game fallback picks.
- **Draft board:** the 20-action draft with Fearless locks. It infers which of the five roles each side has filled and ranks pick and counter-pick suggestions for the roles still open, using team comfort, recent-patch meta strength, historical matchup win rates against the enemy champions already picked, and synergy with allied picks. Each suggestion lists its evidence counts.
- **Live win probability:** a trained model that updates as the draft progresses.
- **Model validation tab:** out-of-sample metrics, baselines, ablations and calibration.
- **Pre-match report:** one click generates a print-ready Cloud9 vs opponent dossier with an executive summary, priority bans, Fearless games 2-5 pool pressure by role, role-by-role champion pools, opening pick ideas and head-to-head history.

## How we built it

- **Data:** 26,912 professional games from 2025-01-11 to 2026-12-19, derived from the GPTilt `lol-esports-matches` dataset (Leaguepedia, CC BY-SA 3.0), compacted into one gzip JSON file.
- **Runtime:** Python standard library only. A small HTTP server serves a vanilla JavaScript UI. No API keys and no network needed.
- **Role inference:** picks in the data are stored in role order, which gives champion-to-role frequencies. Live picks are assigned to distinct roles by maximum likelihood, which resolves flex picks jointly.
- **Win model:** L2-regularised logistic regression implemented in pure Python (Newton-Raphson). Features are walk-forward Elo, champion strength, team comfort, matchup and synergy, computed only from earlier games. `scripts/train_model.py` reproduces the fit and writes `data/win_model.json`.

## Validation

Chronological split: hyper-parameters were selected on a validation window inside the training period. The model was trained on 25,559 games from 2025-01-11 to 2026-09-30 and tested on 1,353 unseen games from 2026-10-01 to 2026-12-19.

| Test period | Accuracy | Brier | Log-loss |
|---|---|---|---|
| **v2.1 full model** | **62.2%** | **0.2218** | **0.6321** |
| Previous v1 model | 60.4% | 0.2272 | 0.6445 |
| Side + Elo only | 59.8% | 0.2301 | 0.6507 |
| Constant baseline | 54.9% | 0.2480 | 0.6891 |

We report these numbers as measured. Draft features improve probability quality over Elo alone, and outcomes remain noisy.

## Challenges

- Live drafts reveal picks in draft order, but the data stores them in role order, so roles had to be inferred.
- Fearless locks interact with role pools, so recommendations must exclude locked champions and already filled roles.
- Avoiding leakage: all model features use only games before the one being predicted, and tuning never touched the test period.

## Accomplishments

- Role-aware recommendations with visible evidence.
- A real out-of-sample validation, shown in the UI.
- A printable coach dossier.
- 50 passing automated tests.

## What's next

- Region-aware team ratings, since Elo across isolated regional leagues is not perfectly comparable.
- Player-level champion pools.
- Export of the report straight to PDF from the command line.

## Built with

Python, JavaScript, HTML/CSS, logistic regression, Elo ratings.

**JetBrains tools:** PyCharm Community Edition 2025.2.6.5.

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

### v2 inspection pass

The headless inspection was rerun after v2. It found an unused parameter in `fearless_series_planner`, an unused local in `annotate_model_deltas`, and an unused import in `tests/test_v2.py`; all three were removed. Remaining findings are the same benign categories as before, plus champion-name spelling notices in the curated champion-tag file.

## Data attribution

GPTilt `lol-esports-matches` (Leaguepedia), CC BY-SA 3.0.
