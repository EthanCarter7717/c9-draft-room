# AI-Powered Workflow Story: Building C9 Draft Room with PyCharm

**Project:** [C9 Draft Room](https://devpost.com/software/c9-draft-room-s6u39t) — Category 2 (LoL): Macro Scouting & Draft Management System  
**Live Browser Demo:** https://ethancarter7717.github.io/c9-draft-room/  
**Demo Video (v2.1):** https://youtu.be/LFSdXdVdu5o  
**JetBrains Tooling:** PyCharm Community Edition 2025.2.6.5 (`.idea/` project, run configurations, headless `inspect.sh`, HTTP Client `api-checks.http`, integrated terminal)

---

## Why we combined PyCharm with an AI-assisted iteration loop

Our goal was a tool a League of Legends coach could open before a match with zero setup: 26,912 real pro games (2025–2026), Fearless Draft awareness, explainable pick/ban recommendations, a chronologically validated win-probability model, and a printable pre-match dossier — running both locally with zero external dependencies and directly in the browser on GitHub Pages.

Speed mattered, but in sports analytics **silent bugs and data leakage** are the fastest way to build a misleading tool. Pairing AI-assisted implementation with **PyCharm's static analysis, run configurations, HTTP Client, and strict walk-forward tests** gave us a tight loop where every hypothesis had to survive both the IDE and an untouched future holdout split.

---

## 1. Grounding the project in PyCharm from day one

Instead of treating the IDE as an afterthought, we checked in the real `.idea/` project configuration so every contributor and judge gets the same workflow out of the box:

- **Three PyCharm Run Configurations** (`.idea/runConfigurations/`):
  - `C9 Draft Room Server` (`python3 -m draftscout.server --port 8000`)
  - `All Tests` (`python3 -m unittest discover -s tests -v`)
  - `Train Win Model` (`python3 scripts/train_model.py`)
- **PyCharm HTTP Client (`api-checks.http`)**: Covers every live endpoint (`/api/meta`, `/api/scout`, `/api/insights`, `/api/h2h`, `/api/model`, `/api/report`, and `POST /api/draft` for both mid-draft states and Fearless Game 3) so we could inspect JSON payloads directly inside the IDE after each engine change.
- **Headless PyCharm Code Inspections (`bin/inspect.sh`)**: Run repeatedly across iterations against `.idea/inspectionProfiles/Project_Default.xml`.

### Concrete issues PyCharm caught and fixed

| Inspection pass | Findings | What changed |
|---|---:|---|
| Initial pass (before Python 3.13 SDK) | 181 | Surfaced missing interpreter config and 49 type-hint warnings |
| After configuring Python 3.13 SDK | 115 | Cleared interpreter noise; exposed a real return-type mismatch on `_role_pool_counts` (`dict[str, Counter]` vs `dict[str, dict[str, Counter]]`) plus unused imports/locals |
| Post-fix v1 pass | 106 | Removed unused `Iterable` import, unused locals (`comfort_lost`, `pre_cols`, `tier`), fixed `_role_pool_counts` return type, marked `_ban_reason` as `@staticmethod`, added missing `urllib.error` import in tests |
| Post-v2 pass | 3 new code findings fixed | Caught unused parameter `unavailable_now` in `fearless_series_planner`, unused local `on_clock` in `annotate_model_deltas`, and unused `subprocess` import in `tests/test_v2.py` — all cleaned up immediately |

---

## 2. Iterative modeling: 60.4% → 61.1% → 62.2% with zero leakage

Every model iteration followed the same rule: **select features and hyperparameters only on the Jul 1 – Sep 30, 2026 validation window**, never on the 1,353 unseen test games (Oct 1 – Dec 19, 2026), and verify 0.0 max floating-point difference between `scripts/train_model.py` and runtime inference in `draftscout/model.py`.

| Iteration | Key additions | Holdout Accuracy | Brier (↓) | Log-loss (↓) | Automated Tests |
|---|---|---:|---:|---:|---:|
| Baseline | Side + Elo only | 59.8% | 0.2300 | 0.6506 | — |
| **v1** | Walk-forward champion strength, team comfort, matchups, synergy | 60.4% | 0.2272 | 0.6445 | 30 passing |
| **v2** | Head-to-head record, 14-day half-life recent champion strength, 10-game form, team experience + trajectory, threat matrix, comp breakdown, Fearless planner | 61.1% | 0.2254 | 0.6407 | 49 passing |
| **v2.1** | Cross-league Elo & strength of schedule (SoS) + SVG/ICO favicon (0 console errors) + 1-decimal model validation UI | **62.2%** | **0.2218** | **0.6321** | **50 passing** |

Our AI-assisted experiment script also tested `HistGradientBoostingClassifier` on the same chronological validation split and confirmed it did not beat L2 logistic regression — so we kept the simpler, transparent, pure-Python model that runs instantaneously in both Python and browser-side WebAssembly (Pyodide) on GitHub Pages.

---

## 3. Automated guardrails that caught real bugs before submission

The biggest payoff of our workflow wasn't writing code faster — it was catching subtle regressions before judges ever saw them:

1. **Training vs. runtime feature parity test (`tests/test_v2.py`)**: Asserts that `DraftScout.model.feature_vector(...)` reproduces `train_model.py`'s walk-forward state to floating-point precision across multiple matchups.
2. **Static-bundle parity test**: Verifies that the browser-only GitHub Pages build (`docs/`) stays in sync with `draftscout/static/` and loads with **0 console errors** and **0 failed HTTP requests**.
3. **End-to-end review before publishing**: Checking the rendered v2.1 demo video caught rounded integer accuracy on the Model Validation table (fixed to 1-decimal precision with a full v2.1 / v2 / v1 / Elo comparison in commit `e7c3f21`), an outdated PyCharm test screenshot (replaced with the clean 50-test passing run in PyCharm), and a closing-slide URL typo — all resolved before publishing the final video.

---

## Takeaway

Using PyCharm's project structure, inspections, run configurations, and HTTP Client alongside rapid AI-assisted experimentation let a small team ship three full iterations (v1 → v2 → v2.1) with honest chronological validation, 50 passing tests, a zero-install live browser demo, and verifiable engineering discipline throughout.
