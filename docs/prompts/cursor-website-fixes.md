# Prompt for the Cursor agent: make the AquaWatch app demo-ready for the course guide

Paste everything below the line into Cursor (Agent mode). It is written for the repo as it stood on 26 Nov 2026 (branch `phase-d/d1-incident-workflow`).

---

You are working on **AquaWatch Jamaica**, a university research prototype. It is a Streamlit app (`app.py`) plus the `aquawatch` package in `src/`. It flags unusual zone-level water flow and pressure patterns for a human to investigate. All data is simulated.

The app will be judged against the course's *Smart Caribbean Utilities End-of-Year AI Project Guide*. Your job is to close the gaps listed below so the app can be demonstrated live, offline and without a developer, by **Friday 4 December** (feature-complete). Feature freeze is **Friday 11 December**.

## Read these first, and follow them exactly

1. `AGENTS.md`: scope, hard rules and definition of done. Its rules override anything here.
2. `.cursor/rules/*.mdc`
3. `docs/MODEL_CARD.md`, `docs/GUIDE_GAP_CHECKLIST.md`, `docs/DEMO_SCRIPT.md`
4. `app.py`, `src/aquawatch/pipeline.py`, `src/aquawatch/detectors.py`, `src/aquawatch/alerts.py`, `src/aquawatch/metrics.py`

## What the guide judges on (summary)

| Area | Weight | What the judges want |
|---|---|---|
| Working prototype and reliability | 30% | It runs start to finish with no developer help, offline, with saved models: "the demo never has to train live". |
| AI method and evaluation | 25% | A sensible AI method compared with a simple baseline, with an honest result on held-out data. Precision and recall are named in §16.4. |
| Industry relevance and value | 20% | A real problem and user, with a believable benefit stated in plain words. |
| Understanding and teamwork | 15% | (People, not code.) |
| Presentation and documentation | 10% | README lets someone else install and run it; data and limits are documented. |

The guide also asks for "one clear before-and-after moment" in the live demo (§18.1). It warns that a beautiful dashboard with no credible, measured AI does not score well.

## Audit: what already works (do not break it)

- The app opens with no exceptions on all three built-in datasets and on upload. Every tab renders: Overview, Alerts, Chart, Metrics and Insights.
- The simulated-data banner is shown on every screen. Wording is careful ("investigate", not "leak confirmed").
- The split is by date. Labels are used only for scoring. Every detector is compared per leak event with 95% CIs and a random baseline.
- The tests, golden results, ruff and mypy all pass. Keep them passing.

## Audit: the gaps, in priority order

These are the measured facts behind each gap. Use them; do not re-derive.

1. **No before-and-after moment.**
   - There is no way in the app to create a leak and watch it get flagged (checklist item R4 is not done; the TODOs in `docs/DEMO_SCRIPT.md` are waiting on it).
   - Right now the presenter can only point at past alarms.
2. **The app trains live on every cold start.**
   - The first load takes about **24 s**, because every detector is fitted inside `_score`.
   - The saved Isolation Forest in `models/` is only used on the small demo CSV, and only when Isolation Forest is selected.
   - The guide says to save models so the demo never trains live.
3. **The AI-versus-baseline story is hidden.**
   - The default detector is the *Flow + pressure rule*, which is a rule, not AI. The Isolation Forest only appears as one row in a table drawn on a canvas.
   - Honest numbers (`aquawatch evaluate --dataset simulated`, 21 held-out leaks):
     - Flow + pressure rule: 19/21 caught, 137/154 real alarms, 0.4 false alarms per zone-week.
     - Isolation Forest: 18/21 caught, 128/167 real alarms, 0.9 false alarms per zone-week.
     - Vote (k of 4, includes the Isolation Forest): 20/21 caught, 0.5 false alarms per zone-week.
     - Random alarms with the same budget: 18/21 caught, but only 35/161 real alarms.
   - So on this data the **Isolation Forest does not beat the simple rule**. The guide says that is a valid result *if stated plainly*. The app must say it plainly and explain why (long leaks make "caught" easy; precision is where methods differ).
4. **There is no plain-English "how the AI works" section in the app** (checklist A3). Judges and symposium guests are not programmers.
5. **The metric names do not match the guide's words.** The guide says *precision* and *recall*; the app says "real alarms / all alarms" and "leak events caught". Keep the event-level definitions, but add the guide's names so a judge can map them.
6. **The chart shows alarm hours as dots only.** Incidents are not shaded, and you cannot jump to one incident (checklist R5).
7. **The "Open incidents" label is wrong.** That number counts every incident in the window; none has a workflow status. Rename it to "Incidents flagged".
8. **The demo dataset label is misleading.** It is "Original demo CSV (14 days, 6 events)" but has `events: None`. Check that the leak-size table and caption behave correctly for it.
9. **There is no one-command "is the demo safe?" check** for the fresh-clone test on another computer (R6).

The incident workflow (D1: acknowledge, field check, close) exists in the CLI and the SQLite store but not in the app. That is Phase D work, covered by `docs/prompts/cursor-phase-d-e.md`. **Do not start it here** unless steps 1–7 below are done and merged.

## Steps, in order (each one a small, reviewable change with tests)

### Step 1: fit once, score many (it unlocks steps 2 and 3)
- In `src/aquawatch/pipeline.py`, split `score_all_methods` into:
  - `fit_detectors(train, test_for_prepare)`, which returns the fitted detectors plus the prepared context needed to score;
  - `score_with(fitted, test)`.
- Keep `score_all_methods` as a thin wrapper, so every existing caller and test, and the golden results, are unchanged.
- Add a test: scoring the same test window through the new path gives exactly the same columns and values as `score_all_methods`.
- Check whether anything in `prepare()` that the fit uses depends on the test window (supply inference, sensor health). If it does, document it, and make sure the fitted state comes only from the training window. **Never let leak labels reach `fit`.** `test_training_never_reads_labels` must keep passing.

### Step 2: no live training in the demo
- Use `st.cache_resource` for the fitted detectors, keyed by dataset path, file hash, cutoff and settings fingerprint.
- Then add a precompute path. Extend `aquawatch train` (or add `aquawatch demo prepare`) so it writes, for each built-in dataset, the scored held-out table into `models/` as CSV, with a small JSON sidecar holding the data SHA-256, cutoff, settings fingerprint and code version.
  - `models/` is gitignored; keep it that way. **Do not** pickle or joblib anything. Fitted estimators go through skops via `src/aquawatch/model.py` only.
- `app.py` loads the precomputed table when the sidecar matches the data and settings. If it does not match, it falls back to live scoring with a clear spinner message.
  - Show in the sidebar which one happened: "Using saved results (prepared <date>)" or "Training live (run `aquawatch train` to speed up the demo)".
- Target: a warm start under 5 s on the simulated dataset. Measure it with `streamlit.testing.v1.AppTest` and report the number.

### Step 3: "Try it: inject a leak" (the before-and-after moment)
- Add it to the Chart tab, or as a new tab named **"Try it"** placed second.
- Controls:
  - zone;
  - start date and time within the held-out window;
  - leak size as a % of that zone's average inflow (for example 3–30%, default 10%);
  - duration in hours (6–72, default 24);
  - a pressure-drop toggle, on by default, scaled from the leak size the same way `src/aquawatch/simulate.py` relates them. If the simulator has no such relation, use a simple documented assumption and state it in the UI.
- Put the injection logic in a new pure function in `src/aquawatch/` (for example `aquawatch/whatif.py: inject_leak(test_df, zone, start, hours, pct, pressure_drop)`), not in `app.py`. It changes **only a copy of the held-out window**, never training data. It adds no labels used by any detector; labels may be set only so the result can be scored.
- Re-score with the **already-fitted** detectors from step 1 (no retraining) and show side by side:
  - before: what the selected detector raised in that zone and window;
  - after: whether the new leak was flagged, hours to first alarm, the incident's plain-language `reason`, its estimated extra water, and which other detectors would also have caught it (one line each);
  - the flow and pressure chart for that zone and window, with the injected period shaded and the new alarm hours marked.
- Wording: say "flagged for investigation", never "leak detected/confirmed". Keep the banner.
- Tests:
  - a 30% leak for 24 h is flagged by the Flow + pressure rule;
  - a 1% leak is usually not flagged (assert it, and explain this as the detector's honest limit);
  - the function never mutates its input;
  - training data and fitted state are unchanged by an injection.

### Step 4: make the AI and its evaluation visible and honest
- Add a **"Does the AI beat the simple rule?"** panel at the top of the Metrics tab, and a one-line version on Overview when labels exist.
  - Generate it from the computed numbers; do not hard-code it. Compare the Isolation Forest with the Flow + pressure rule and the random baseline: leaks caught (recall), real alarms ÷ all alarms (precision), false alarms per zone-week and median hours to detect.
  - Write the verdict in plain words using the actual numbers. For example: "On this simulated data the Isolation Forest caught 18 of 21 leaks; the simple rule caught 19 with fewer false alarms. The AI did not beat the rule here. The vote, which combines the AI with three rules, caught 20 with 0.5 false alarms per zone-week."
  - Pick the wording by comparing the numbers, including the case where the AI does win, and the case where the CIs overlap ("too few leaks to call a winner").
- Rename the metric columns to carry both names, for example "recall: leaks caught (95% CI)" and "precision: real alarms ÷ all alarms (95% CI)". Keep point-wise precision and recall in the table, but **after** the event-level columns. Never show them alone (AGENTS.md hard rule 3).
- Add a **"How the AI works"** expander in plain words, about 120 words, with no jargon left unexplained:
  - It learns each zone's normal flow and pressure for every hour and weekday or weekend from the earlier 60 days.
  - The Isolation Forest scores how unusual each hour's flow-up and pressure-down combination is.
  - What it never sees: the leak labels.
  - Its limits: simulated data only, no location of the pipe, small leaks under about 5% of inflow are often missed, and long supply cuts are masked.
  - Link `docs/MODEL_CARD.md`.
- Do **not** change `configs/default.toml` thresholds. If you think `[app] default_detector` should change (for example to the vote), stop and ask, with the numbers.

### Step 5: smaller app fixes
- Overview: rename "Open incidents" to "Incidents flagged".
- Chart:
  - shade each incident from `build_event_alerts` for the selected detector (light red), in addition to the orange ground-truth bands;
  - add an "Incident" selectbox that sets the zone and date window to that incident (±2 days).
- Fix the demo dataset label and events handling (gap 8). If the demo CSV has labels but no events file, either build the events table from the labels with the existing helpers or drop "6 events" from the label.
- Make sure every tab works with **no internet**: no remote fonts, images or CDNs.
- If you want to set `gatherUsageStats = false` in `.streamlit/config.toml`, ask first. It is a new config file.

### Step 6: the demo safety check (R6)
- Add `scripts/demo_check.py`, a thin wrapper around a new CLI command `aquawatch demo check`. Using `AppTest`, it:
  - loads every built-in dataset;
  - switches through every detector;
  - runs one injection;
  - asserts no exceptions and that the banner is present;
  - prints the load times;
  - exits non-zero on any failure.
- Mention it in the README Quick start, as the command to run on a fresh clone and on the presentation laptop.

### Step 7: docs (only facts the code produces; never invent research)
- `docs/DEMO_SCRIPT.md`: fill in the click path and the TODO lines in the spoken script, using the real controls from step 3. Keep it under 2 minutes. Keep the honest-limit line.
- `README.md`:
  - add a short "Results (held-out, simulated)" section, using the numbers from a fresh `aquawatch evaluate --dataset simulated` run (event-level, with CIs and the random baseline);
  - state plainly whether the AI beat the rule;
  - add the demo-prepare and demo-check commands.
- `docs/GUIDE_GAP_CHECKLIST.md`: tick only R3, R4, R5 and A3, and only if they are really done. **Do not** tick R6–R8 or A4: those need the team.
- `docs/research_log.md`, `docs/CONTRIBUTION_LOG.md`, `docs/pitch/`, `reports/`, `research_notes/`: **do not edit.** They need the team's own research and names.

## Rules for how you work

- Stay inside `AGENTS.md` scope. Ask first before:
  - adding dependencies (everything above is possible with what is installed: streamlit, plotly, pandas, scikit-learn, skops);
  - changing CI;
  - deleting files;
  - changing thresholds;
  - adding any network, LLM or API call. The app must run offline; do **not** wire the Cursor or any other LLM key into the app.
- Hard rules: no labels in training; no tuning on the test window; event-level reporting; no overstated claims; no committed model files; no secrets (never read or print `.env`).
- After each step, run:
  - `python -m ruff check .`
  - `python -m ruff format --check .`
  - `python -m mypy`
  - `python -m pytest -q --cov` (80% or more)
- Results must not move. If `tests/test_golden_results.py` fails, you changed detection; stop and explain. Do not update the golden file unless the change is intended, and say why.
- Do not commit or push unless the person asks.
- Your final message lists:
  - what changed, per step;
  - the commands you ran and their results;
  - the cold-start and warm-start times you measured;
  - anything you did not verify (especially anything visual, which needs a person to click through `python -m streamlit run app.py`).
