# Contribution log

Guide §3.3: date, who, what. It protects individual contribution marks.

**How this log was built (8 December 2026).** Part A is copied from the GitHub commit
history of https://github.com/Quad3211/AquaWatch, so every row can be checked against a commit.
Work that never went into a commit (research, testing, rehearsals, slides, the board review)
is not in git, so each member records it in Part B in their own words. Nothing in Part B has
been filled in on anyone's behalf.

## Roles (from `TEAM_WORK_SPLIT.md`)

| Person | Role | Owns |
|---|---|---|
| Nathanael Coote | Team lead / integrator | Scope, repo, glue code, README, trainer updates |
| Nickel Small | Data and model (primary) | Isolation Forest, training split, model module |
| Nicholas Smalling | Data and model (support) | Data loader, baseline rule, metrics, data notes |
| Jason Williams | Interface (primary) | Streamlit layout, alert table, navigation |
| Romaro Dixion | Interface (support) | Charts, inject-demo controls, UI polish |
| Mahatma Williams | Tester and presenter | Scenario checklist, demo rehearsal, slide and demo notes |

## Part A: work recorded in git (one row per commit)

| Date | Person (git account) | What was done | Evidence |
|---|---|---|---|
| 2026-11-18 | Nathanael Coote | Created the GitHub Project board; linked issues | https://github.com/users/Quad3211/projects/1 |
| 2026-11-18 | Nathanael Coote | Lock Stage 0 scope and publish the AquaWatch test-product skeleton. | commit `ab3d039` |
| 2026-11-18 | Nathanael Coote | Add guide gap checklist, research log, and Stage 0 hardening stubs. | commit `45d39d0` |
| 2026-11-18 | Nathanael Coote | Document the Stage 0 GitHub Project board for the team. | commit `4c0e594` |
| 2026-11-18 | Nathanael Coote | Add beginner step-by-step Stage 0 task instructions for every teammate. | commit `5135cd0` |
| 2026-11-19 | Romaro Dixion | Initial | commit `c9e6cf3` |
| 2026-11-19 | Nicholas Smalling | docs: add local NWC research to risk section | commit `2e6dea6` |
| 2026-11-22 | Nathanael Coote | Add industry-readiness research report and notes | commit `260b772` |
| 2026-11-22 | Nathanael Coote | Phase 0: label-free training, event-level metrics, data checks, CI | commit `cb5ddf2` |
| 2026-11-22 | Nathanael Coote | Phase 1: WNTR leak simulator, weekday/weekend profile, baseline ladder | commit `c6b6360` |
| 2026-11-24 | Nathanael Coote | App upgrade for the demo: dataset switch, detector picker, incidents, chart | commit `32a080f` |
| 2026-11-24 | Nathanael Coote | Test on the BattLeDIM 2020 benchmark; fairer scoring and a rolling baseline | commit `478e546` |
| 2026-11-24 | Nathanael Coote | Add AI agent guardrails (AGENTS.md and Cursor rules) | commit `a42460c` |
| 2026-11-24 | Nathanael Coote | DMA sizing study: how small must a metered zone be? | commit `c635724` |
| 2026-11-24 | Nathanael Coote | Hook up the Cursor CLI agent with a key from .env, within project limits | commit `7e52e5b` |
| 2026-11-24 | Nathanael Coote | Add a step-by-step build guide from prototype to pilot-ready system | commit `f817dea` |
| 2026-11-24 | Nathanael Coote | A2: golden results test so refactors cannot move results by accident | commit `e7fe22d` |
| 2026-11-24 | Nathanael Coote | A1: make AquaWatch an installable package with an `aquawatch` command | commit `5858d77` |
| 2026-11-24 | Nathanael Coote | A3: typed, versioned settings in configs/default.toml | commit `3fd6584` |
| 2026-11-24 | Nathanael Coote | A4: shared domain types (LeakEvent, Alarm, Incident, RunInfo) | commit `6c8582e` |
| 2026-11-24 | Nathanael Coote | A5: one Detector interface (fit / score / alarms) and a registry | commit `6e512cc` |
| 2026-11-24 | Nathanael Coote | A6: CI quality gates (type checking and an 80% coverage gate) | commit `baeebdd` |
| 2026-11-24 | Nathanael Coote | Build guide: record Phase A progress and deviations | commit `fc47229` |
| 2026-11-25 | Nathanael Coote | Fix QA findings: clear CLI errors, dead-meter handling, detection window | commit `57f7aa0` |
| 2026-11-25 | Nathanael Coote | Fix code-review findings on PR 20 | commit `bd67a8a` |
| 2026-11-25 | Nathanael Coote | Finish QA items: enforce formatting, dev requirements, testable upload path | commit `7475f2f` |
| 2026-11-25 | Nathanael Coote | B1: walk-forward evaluation with label-free, budget-tuned thresholds | commit `fe14e4e` |
| 2026-11-25 | Nathanael Coote | B2: intermittent supply (lock-offs and refill surges) | commit `1f03007` |
| 2026-11-25 | Nathanael Coote | B3 + B4: persistence features, vote detector, ablation, model card | commit `ebf63c4` |
| 2026-11-25 | Nathanael Coote | Phase C: operational store, ingestion and the hourly scoring job | commit `9118005` |
| 2026-11-26 | Nathanael Coote | feat(workflow): add D1 incident state machine and CLI | commit `02dac12` |
| 2026-11-26 | Nathanael Coote | feat(demo): offline scores, inject what-if, and honest AI panel | commit `56368d1` |
| 2026-12-08 | Nathanael Coote | feat: REST API, live warnings view, real map, Docker and new docs | commit `234a2c4` |
| 2026-12-08 | Nathanael Coote | docs: deploy guide for Streamlit Community Cloud; visitor-friendly live-training note | commit `d29fd58` |
| 2026-12-08 | Nathanael Coote | feat(api): shared API key and Railway hosting | commit `d0701e9` |

## Part B: research and build work recorded in the group's own task documents

These rows come from the Owner columns of `docs/research_log.md` (guide §12 research) and
`docs/GUIDE_GAP_CHECKLIST.md` (tasks ticked done). Dates are the due dates in those documents
("by"). Each member should read their rows, correct anything wrong, and add anything missing,
so they can explain every row to the board.

| Date | Person | What they did | Evidence |
|---|---|---|---|
| by 2026-11-21 | Mahatma Williams | Researched three real-world uses of AI for leak detection: FIDO Tech acoustic sensors with a Chicago-area utility, TaKaDu event management at SAPAL (Mexico), and Thames Water's satellite + AI leak hunt with Origin Orbit; recorded what each did and its provider-reported result | `docs/research_log.md` §2; links in `docs/AquaWatch_Research_and_Sources.md` §3 |
| by 2026-11-21 | Mahatma Williams | With Nicholas, analysed the harm of wrong alerts (false alarms waste crew time and erode trust; misses let loss continue) and the mitigations | `docs/research_log.md` §6; `docs/GUIDE_GAP_CHECKLIST.md` I3 |
| by 2026-12-04 | Mahatma Williams | Wrote the 2-minute demo card and led the demo rehearsal | `docs/GUIDE_GAP_CHECKLIST.md` D2; `docs/DEMO_SCRIPT.md` |
| 2026-11-19 | Nicholas Smalling | Added local NWC research to the risk section and source register | commit `2e6dea6`; `docs/research_log.md` §6 |
| by 2026-11-21 | Nicholas Smalling | Researched the data question: what a real utility would use (zone flow/pressure logger exports, DMA telemetry), what we use instead (demo CSV, WNTR simulation, BattLeDIM/LeakDB benchmarks), the assumptions, and licence/privacy | `docs/research_log.md` §4 |
| by 2026-11-21 | Nicholas Smalling | Chose the baselines (flow >25% rule, flow + pressure, night flow, CUSUM, vote) and the event-level metrics (leaks caught, precision, false alarms per zone-week, time to detect, 95% CIs, random baseline) | `docs/research_log.md` §5; `docs/EVALUATION.md` |
| by 2026-12-04 | Nicholas Smalling | Kept the chronological train/test split, put baseline-vs-AI metrics in the app and CLI, and re-ran and signed off the final held-out numbers in the README | `docs/GUIDE_GAP_CHECKLIST.md` A1, A2, A4 |
| by 2026-11-21 | Nickel Small | Researched and justified the AI technique: Isolation Forest on zone/hour flow and pressure deviations, unsupervised, with no leak labels | `docs/research_log.md` §5 |
| by 2026-11-21 | Nickel Small | Wrote the plain-English explanation of Isolation Forest and, with Nathanael, its limits (an alert is not a confirmed leak; the forest did not beat the flow + pressure rule on false alarms) | `docs/research_log.md` §5; `docs/MODEL_CARD.md`; `docs/GUIDE_GAP_CHECKLIST.md` A3 |
| by 2026-11-27 | Nickel Small | Saved the Isolation Forest and expected-flow profile under `models/`, and with Jason made the app load the saved model for the demo | `docs/GUIDE_GAP_CHECKLIST.md` R2, R3 |
| by 2026-11-20 | Jason Williams | Added the "simulated data" research-prototype banner to every app screen | `docs/GUIDE_GAP_CHECKLIST.md` R1 |
| by 2026-11-27 | Jason Williams | With Nickel, made the app load the saved model so the demo never trains live; with Romaro, built the live inject demo (flow up + pressure down gives an alert with its reason) | `docs/GUIDE_GAP_CHECKLIST.md` R3, R4 |
| 2026-11-19 | Romaro Dixion | Uploaded the first app skeleton (app, config, README, data notes, team split) | commit `c9e6cf3` |
| by 2026-11-27 | Romaro Dixion | Built the chart with the alert window highlighted, and with Jason the live inject-a-leak demo controls | `docs/GUIDE_GAP_CHECKLIST.md` R4, R5 |
| by 2026-11-21 | Nathanael Coote | Researched the problem and Caribbean context: NWC non-revenue water (OUR FY2024/25 about 74%), intermittent supply and lock-offs, existing NWC/Miya programmes, and the claims we must not make | `docs/research_log.md` §1, §3; `docs/INDUSTRY.md`; `docs/STAGE0_SCOPE.md` |

**Still open in the checklist (not done yet):** fresh-clone test on a second computer
(Mahatma + Nathanael, R6), backup demo video (Mahatma, R7), README sign-off after that test
(D1), and each member's 1-minute "what I built" (all, D3).
