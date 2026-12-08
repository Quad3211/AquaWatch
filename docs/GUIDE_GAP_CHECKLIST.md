# Smart Caribbean Utilities guide — gap checklist

Mapped from *Smart Caribbean Utilities End-of-Year AI Project Guide* (2026).  
Use with GitHub issues. Tick here when the matching issue is Done.

**Repo:** https://github.com/Quad3211/AquaWatch

## Process (§3, §20)

| # | Gap | Owner | Due | Done |
|---|---|---|---|---|
| P1 | Project board (To Do / In Progress / Testing / Done) with one owner per task — [board](https://github.com/users/Quad3211/projects/1) | Nathanael | 20 Nov | [x] |
| P2 | Contribution log started and updated each session | Nathanael + all | ongoing | [ ] |
| P3 | Two 15-min check-ins per week (Mon + Thu) | Nathanael | ongoing | [ ] |

## Prototype reliability (§14, 30% marks)

| # | Gap | Owner | Due | Done |
|---|---|---|---|---|
| R1 | Simulated-data banner on every Streamlit screen | Jason | 20 Nov | [x] |
| R2 | Save Isolation Forest (+ profile) under `models/` | Nickel | 27 Nov | [x] |
| R3 | App loads saved model for demo (no live retrain required) | Jason + Nickel | 27 Nov | [x] |
| R4 | Live inject demo: flow↑ + pressure↓ → alert + reason | Romaro + Jason | 27 Nov | [x] |
| R5 | Plotly (or clear chart) with alert window highlighted | Romaro | 27 Nov | [x] |
| R6 | Fresh-clone test on a second computer | Mahatma + Nathanael | 4 Dec | [ ] |
| R7 | Backup demo video recorded | Mahatma | 11 Dec | [ ] |
| R8 | Feature freeze (slides only after this) | All | 11 Dec | [ ] |

## AI method & evaluation (§16, 25% marks)

| # | Gap | Owner | Due | Done |
|---|---|---|---|---|
| A1 | Keep chronological split only (no random shuffle) | Nicholas | ongoing | [x] |
| A2 | Baseline vs AI metrics shown in app + CLI | Nicholas | 20 Nov | [x] |
| A3 | Plain-English Isolation Forest + limits note | Nickel | 21 Nov | [x] |
| A4 | Final held-out numbers recorded in README before board (draft table is in; Nicholas re-runs and signs off) | Nicholas | 4 Dec | [x] |

## Industry relevance (§12, 20% marks)

| # | Gap | Owner | Due | Done |
|---|---|---|---|---|
| I1 | Fill `docs/research_log.md` §12 answers | Split (see research log) | 21 Nov | [x] |
| I2 | Claims we can / cannot make (pitch-safe list) | Nathanael | 21 Nov | [x] |
| I3 | Harm of wrong alerts (false alarm vs miss) | Nicholas + Mahatma | 21 Nov | [x] |

## Docs & presentation (§17–18, 10% marks)

| # | Gap | Owner | Due | Done |
|---|---|---|---|---|
| D1 | README install / sources / limits complete (needs the fresh-clone test, R6) | Nathanael + Mahatma | 4 Dec | [ ] |
| D2 | 2-minute demo card + rehearsal | Mahatma | 4 Dec | [x] |
| D3 | Each member 1-minute “what I built” | All | 7 Dec | [ ] |
| D4 | Board pack: slides PDF, README, data notes, eval, contribution log | Nathanael | 8 Dec | [ ] |

## Explicitly out of scope (do not open issues for these yet)

- Live NWC/SCADA feeds  
- Login / cloud hosting / mobile app  
- Switching to Project A/C/D/E/F  
- Claiming confirmed leaks or real water savings from synthetic metrics  
