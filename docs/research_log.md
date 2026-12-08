# Research log (Guide §12)

**Group:** AquaWatch Jamaica — Group 13  
**Project type:** Project G (own idea) — water-network anomaly investigation leads  
**Rule:** Every answer needs a source link. Prefer OUR / NWC / JIS / peer-reviewed or official case studies.

Full source register: [AquaWatch_Research_and_Sources.md](AquaWatch_Research_and_Sources.md)  
Pitch-safe industry summary: [INDUSTRY.md](INDUSTRY.md)

---

## 1. The problem

| Question | Answer | Owner | Status |
|---|---|---|---|
| Who has this problem? | Utility NRW / leakage / network ops teams (NWC context; future performance-based contractors) | Nathanael | Done |
| How does it cost time/money/safety? | High NRW wastes treated water; crews need help choosing which zone to check first | Nathanael | Done |
| How is it handled today without AI? | DMAs, pressure zones, loggers, Miya partnership, acoustic / thermal field work | Nathanael | Done |

**Final paragraph (Nathanael):**

Jamaica’s National Water Commission reports very high non-revenue water — OUR FY2024/25 about 74% of production ([OUR Annual Report 2024–2025](https://our.org.jm/wp-content/uploads/2025/12/Annual-Report-2024-2025-low-res-compressed.pdf)); a later JIS statement cited about 70% ([JIS, 1 Oct 2026](https://jis.gov.jm/nwc-working-to-reduce-water-loss/)). Much of that is invisible underground loss plus other water-balance components. Ops teams already use DMAs, pressure management and field leak detection with partners such as Miya ([JIS on Portmore programme](https://jis.gov.jm/features/nwc-miya-non-revenue-water-reduction-programme-yielding-positive-outcomes/)). AquaWatch is proposed only as software that ranks unusual zone flow/pressure patterns so a person knows where to investigate first — not as a confirmed leak finder.

---

## 2. Real examples (two+ worldwide)

| Example | What they did | Reported result (as published) | Owner | Status |
|---|---|---|---|---|
| FIDO Tech / Chicago-area utility | Acoustic sensors + AI to locate hidden main leak | Provider case study: large daily loss estimate; water-loss reduction claimed | Mahatma | Done |
| TaKaDu / SAPAL (Mexico) | Central event management from telemetry | Provider case study: priority cases, repairs, NRW recovered estimate | Mahatma | Done |
| Thames Water / Origin Orbit | Satellite + AI leak hunt | Provider/news-reported litres/day estimate | Mahatma | Done |

**Important:** These are **provider-reported**, not AquaWatch results. Links in [AquaWatch_Research_and_Sources.md](AquaWatch_Research_and_Sources.md) §3.

**Summary bullets:**

1. **FIDO / Chicago:** overnight acoustic sensors + AI analysis; case study reports locating a hidden main leak and a large estimated daily loss ([FIDO case study](https://fido.tech/case-studies/chicago-water-utility-fido-direct/)).
2. **TaKaDu / SAPAL:** continuous telemetry event management; case study reports priority cases, repairs and estimated NRW recovered ([TaKaDu](https://www.takadu.com/case-study/sapal/)).
3. **Thames / Origin Orbit:** satellite-AI trial alongside acoustics; utility news reported many leaks identified and a large estimated daily saving ([Thames Water, Aug 2026](https://www.thameswater.co.uk/news/2026/aug/thames-water-uses-satellites-ai-and-thousands-of-acoustic-sensors-to-hunt-down-leaks-as-south-east-drought-pressure-intensifies)).

---

## 3. Caribbean context

| Question | Notes | Owner | Status |
|---|---|---|---|
| What is different here? | High reported NRW; intermittent supply / lock-offs; existing NWC/Miya programmes | Nathanael | Done |
| What must we not claim? | Not “first leak detection in Jamaica”; not replacing NWC/Miya | Nathanael | Done — [STAGE0_SCOPE.md](STAGE0_SCOPE.md), [INDUSTRY.md](INDUSTRY.md) |

**Caribbean bullets:**

1. Reported NRW for NWC is among the highest publicly discussed in the region; figures must be dated and defined carefully (OUR vs later statements).
2. Intermittent supply and drought lock-offs are real operating conditions — refill surges look like bursts; our `intermittent` scenario and `supply.py` exist for that reason.
3. NWC/Miya already run DMA and field leak-detection programmes; AquaWatch must position as a complementary ranking layer, not a replacement.
4. Private acoustic / thermal services (e.g. HTG, Lapidary) already exist for property and diagnostic work — do not claim to be Jamaica’s first leak-detection service.

---

## 4. The data

| Question | Answer | Owner | Status |
|---|---|---|---|
| What would a real utility use? | Zone flow/pressure logger exports, DMA/pressure-zone telemetry | Nicholas | Done |
| What do we use? | Demo CSV + WNTR sim + optional BattLeDIM/LeakDB | Nicholas | Done |
| Assumptions? | See data notes / DATASHEET / [DATASETS.md](DATASETS.md) | Nicholas | Done |
| Licence / privacy | Synthetic or public CC benchmarks; no real customer identifiers | Nicholas | Done |

---

## 5. The AI

| Question | Answer | Owner | Status |
|---|---|---|---|
| Technique + why | Isolation Forest on zone/hour flow & pressure deviations (unsupervised; no leak labels) | Nickel | Done |
| Baseline | Flow >25%; also flow+pressure, lagged MNF, CUSUM, vote | Nicholas | Done |
| Metric | Event-level catch / precision / false alarms per zone-week / time-to-detect + 95% CIs + random | Nicholas | Done — [EVALUATION.md](EVALUATION.md) |
| Limits | Alert ≠ leak; synthetic ≠ field proof; IF did not beat flow+pressure on WNTR false-alarm burden | Nickel + Nathanael | Done — [MODEL_CARD.md](MODEL_CARD.md) |

**Plain-English model blurb (Nickel):**

Isolation Forest is an unsupervised model: it learns what “crowded” (normal) readings look like without being told where leaks were. Unusual combinations of flow-and-pressure deviation get high scores and become investigation alarms. We always compare it to simple rules on the same held-out window. On our 120-day simulation the flow + pressure rule and CUSUM remain strong; the forest is one tool among several, not a magic leak confirmer. Optional Grok chat only **explains** docs and on-screen results — it does not detect leaks.

---

## 6. Risks / harm

| Risk | Who could be harmed? | Mitigation | Owner | Status |
|---|---|---|---|---|
| Too many false alerts | Crews waste time; operators ignore the tool | Report false alarms/zone-week; human verify; alarm budgets | Nicholas + Mahatma | Done |
| Missed real anomalies | Leaks continue longer | Report recall with CI; never claim 100%; DMA sizing guidance | Nicholas + Mahatma | Done |
| Overclaiming on synthetic data | Trainers/industry lose trust | Banner + datasheets + claims list | Nathanael | Done |

**Risk paragraph:**

A false alarm costs crew time and, if frequent, trains operators to ignore the tool. A miss lets loss continue. We therefore publish event recall **with** false alarms per zone-week, confidence intervals and a random baseline, keep thresholds fixed (or tune only on validation), and force investigate-not-confirmed wording everywhere. Synthetic and public-benchmark scores are upper bounds until tested on approved NWC data in shadow mode.

---

## Claims checklist (pitch-safe)

**Can say**

1. AquaWatch flags unusual patterns for investigation.  
2. On the **named** simulated or benchmark run, quote the event-level table (catch count, false alarms/zone-week, CI, random baseline) — e.g. README / DATASHEET for `simulated`.  
3. Designed to complement logger data and field checks.  
4. Training never uses leak labels; supply cuts/refills are masked so refill surges are not treated as leaks.

**Must not say**

1. Confirms a leak.  
2. Pinpoints the pipe.  
3. Saves X m³ of real NWC water.  
4. Outperforms NWC/Miya in the field.  
5. That Isolation Forest is always better than a simple rule (on our WNTR data it is not, on false-alarm burden).  
6. That BattLeDIM/LeakDB runs are official competition leaderboard scores.

Owner: **Nathanael** — keep this list current with [INDUSTRY.md](INDUSTRY.md).
