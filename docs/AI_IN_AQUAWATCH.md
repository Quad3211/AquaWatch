# AquaWatch Jamaica: what it does, its features, and how it uses AI

This write-up answers four questions: what the app does, what its features are, how each feature works, and how much the app uses AI (scored out of 10). The **Ask AquaWatch** chat in the app reads this file to answer the same questions.

All numbers below come from **simulated data**. AquaWatch is a university research prototype. It is not connected to any real utility system and is not endorsed by NWC. A warning means "go and check this area", never "a leak is confirmed".

## 1. What AquaWatch does

Jamaica loses a large share of its treated water before it reaches a paying customer, much of it through leaks that nobody sees because the water soaks into the ground instead of coming up onto the road. Utilities divide the pipe network into metered areas (zones, also called DMAs) and measure how much water flows into each one and at what pressure. A hidden leak shows up as *more water going in than normal, often with a small drop in pressure*, and often most clearly at night, when people use the least water. Spotting that by eye across many zones and thousands of hourly readings is slow, so leaks can run for weeks.

AquaWatch watches the hourly flow and pressure readings of every zone and flags the ones that look unusual for that zone, that day and that hour, so a crew knows **where to check first**. It does this in three steps:
1. It **learns what normal looks like** for each zone from past readings, without being told where the leaks were.
2. It **compares** each new hour with that normal, using an AI anomaly detector (Isolation Forest) alongside simpler statistical rules.
3. It **turns unusual hours into ranked warnings**, each with a plain-language reason and an estimate of the extra water.

A Streamlit dashboard explains the results in plain words, lets you add a pretend leak to see whether it is caught, and has an AI chat assistant that answers questions about the project.

## 2. Feature list

| # | Feature | Uses AI? |
|---|---|---|
| 1 | Learned "normal" flow for every zone, day type and hour | Statistical learning (no labels) |
| 2 | Isolation Forest anomaly detector | **Yes: machine learning** |
| 3 | Isolation Forest variants (persistence, flow-only) | **Yes: machine learning** |
| 4 | Rule-based detectors (flow rule, flow + pressure rule, night flow, CUSUM) | No: statistics |
| 5 | Vote detector that combines the AI with the rules | **Yes, partly** (ensemble) |
| 6 | Label-free training, with data cleaning (sensor health, supply cuts) | Supports the AI |
| 7 | Honest evaluation: per-leak scoring, confidence intervals, random baseline, walk-forward | Measures the AI |
| 8 | Ranked warnings with plain-language reasons | Uses AI output |
| 9 | Plain-language dashboard (At a glance, Warnings, charts) | Shows AI output |
| 10 | Try a pretend leak (what-if test) | Runs the AI live |
| 11 | **Ask AquaWatch**: Grok chat + local doc RAG, with safe actions | **Yes: LLM + retrieval** |
| 12 | Hydraulic network simulator with injected leaks | No: physics model |
| 13 | Public benchmark tests (BattLeDIM, LeakDB, Halifax DMA) | Tests the AI |
| 14 | Zone sizing study | Tests the AI |
| 15 | Operational store, hourly scoring job and crew workflow | Runs the AI on a schedule |
| 16 | AI-assisted development (Cursor agent under project rules) | **Yes: AI coding agent** |
| 17 | IWA NRW / UARL / ILI planning metrics (`aquawatch nrw`) | No: planning formulas (illustrative) |
| 18 | Optional LDIMBenchmark runner (`aquawatch ldim`) | Tests detectors via an external harness |
| 19 | Local plain reports, crew briefs, priority briefs + optional Explain AI | Local always; **Grok** only on button / `--explain` |
| 20 | Isolation Forest + neighbours (shared-network flow feature) | **Yes: machine learning** (label-free) |
| 21 | Investigation brief (visit order + why reported; optional Grok rewrite) | Local always; **Grok** button-only (does not detect) |
| 22 | Learned forecast of normal flow (`--profile forecast`, optional) | **Yes: machine learning** (gradient boosting, label-free) |

## 3. Each feature in detail

### 1. Learned "normal" flow
For each zone, AquaWatch learns the typical (median) inflow and pressure for every hour of the day, separately for weekdays and weekends, from the training period. Every new reading is then expressed as a **deviation from normal**: "how much more water than usual for 3 a.m. on a Tuesday in Zone 02?". A rolling 28-day version keeps the normal up to date as habits change. This is the foundation every detector uses (`src/aquawatch/model.py`).

### 2. Isolation Forest (the core AI model)
Isolation Forest is an **unsupervised machine-learning model** from scikit-learn: it learns from unlabelled data, so nobody has to tell it where leaks were. It builds 300 random decision trees that try to "isolate" each reading. Normal readings sit in a crowd and take many splits to isolate; unusual readings are isolated in a few splits, so they get a high anomaly score. AquaWatch feeds it two features per hour: the flow deviation and the pressure deviation. Readings with the highest scores (about 1% of hours) become alarms. The trained model is saved safely with `skops` (not pickle) and the app loads saved scores so the demo is fast (`src/aquawatch/model.py`, `src/aquawatch/detectors.py`).

### 3. Isolation Forest variants
- **With persistence:** the model also gets the average flow deviation over the last 6 and 24 hours, so it can see how long flow has been high. Real leaks last; one odd hour is usually noise. In walk-forward testing this caught 17 of 25 leaks instead of 11 of 25, at a similar low false-alarm rate.
- **Flow only:** the same model without pressure. The ablation study (`aquawatch ablation`) found pressure did not help the AI on this simulated network, and this variant tests that.

### 4. Rule-based detectors
Simple, explainable checks that act as the yardstick the AI must beat:
- **Flow rule:** flow more than a set percentage above normal.
- **Flow + pressure rule:** flow clearly up *and* pressure down together (the app's default, chosen in advance: it flags within hours with few false alarms. On the current simulated split, lagged night flow and CUSUM catch more test leaks, so the default is not the top scorer; it is kept fixed rather than re-picked on test results).
- **Night flow (MNF):** extra water between 2 and 4 a.m., when legitimate use is lowest, against a **lagged** median of earlier nights so a new leak cannot enter its own baseline.
- **CUSUM:** adds up small, steady excesses over time (optional hold across supply-masked hours); design false-alarm spacing under N(0,1) is printable without retuning on the test window.

### 5. Vote detector
Raises an alarm when at least 2 of 4 core detectors (including the Isolation Forest) agree. This "ensemble" combines the AI's pattern-spotting with the rules' reliability. Where supply is intermittent, it was the best method in walk-forward testing: 23 of 25 test leaks caught at about 0.2 false alarms per zone a week.

### 6. Label-free training and data cleaning
The leak labels in the simulated data are **never used for training**, only for marking results afterwards (a test enforces this). Instead, training removes unusual rows with a robust statistical filter. Before training, AquaWatch also removes readings that would teach the AI the wrong lesson:
- **Sensor health:** flat-lined, zero or baseline-less meter readings are flagged as data problems, not leaks (`sensor_health.py`).
- **Supply cuts and refills:** many Jamaican zones run on lock-off schedules. When supply returns, rooftop tanks refill and flow surges, which looks just like a burst. AquaWatch detects cuts (from a schedule or by inference) and masks the 4 refill hours (`supply.py`). Without this, the AI's false alarms in those zones were about 10 times higher.

### 7. Honest evaluation
Every detector, AI or not, is scored with the same code (`metrics.py`):
- **per leak event**: leaks caught, real vs false alarms, false alarms per zone-week, hours to detect;
- with **95% confidence intervals**, because 21 test leaks is a small sample;
- against **random alarms at the same budget**, to show the result is not luck;
- with **walk-forward testing**: the model is trained and tuned on earlier weeks (without labels) and tested on the next unseen weeks, repeated over 4 folds.

### 8. Ranked warnings with plain-language reasons
Flagged hours in the same zone are merged into one warning. Each warning gets the extra water in litres, how long it lasted, the pressure change, and a reason anyone can read, for example "Up to 29% more water than normal went into this area, over 11 hours. Some of it was at night, when people use the least water, so it is worth checking for a leak." Warnings are ranked by extra water, and each one comes with a next step (check the meter, then send a crew for an acoustic survey) (`alerts.py`).

### 9. Plain-language dashboard
The Streamlit app is written for people with no water or AI training:
- **At a glance:** the headline in one sentence, extra water in litres and Olympic swimming pools, traffic-light area cards (go first / check soon / looks normal), and flow charts.
- **Warnings:** the ranked list with reasons.
- **One area over time:** measured vs normal flow and pressure, with warnings shaded.
- **How well it works:** "Is the AI better than a simple check?" answered in plain words, with the full scorecard for analysts.
- A banner on every page says the data is simulated.

### 10. Try a pretend leak
You pick an area, a start time, a size and a duration. AquaWatch adds that leak to a copy of the test data and runs the detector again live, then says "Flagged for investigation" (and after how many hours) or "Not flagged". This shows the AI working on input it has never seen (`whatif.py`).

### 11. Ask AquaWatch (AI chat assistant)
A chat tab inside the app, powered by **Grok (xAI)** plus **local TF-IDF RAG** over allowlisted project docs (`rag.py`, `llm.py`). The allowlist is listed in `src/aquawatch/rag.py` and mapped in `docs/INDEX.md` (product docs, datasets, evaluation, thresholds, app UI, industry summary, benchmarks, README, and data datasheets). It skips `research_notes/`, `reports/`, pitch decks and secrets. It can:
- answer questions using retrieved chunks (for example `docs/AI_IN_AQUAWATCH.md`, `docs/DATASETS.md`, `docs/BATTLEDIM.md`) and what the app is showing right now;
- see the period, method, warnings and top zones, so it can answer "which area should a crew visit first, and why?";
- explain things in plain words for non-experts;
- run a fixed list of **safe actions** from buttons: lint check, type check, the presentation demo check, compare every method, run all tests, show the settings.

It is built to be safe: answers must stay grounded in retrieved text and on-screen context; it cannot change files; only the listed actions can run; API keys are never shown (`assistant.py`). Put `GROK_API_KEY` in `.env`. Optional fallback: `AQUAWATCH_CHAT_BACKEND=cursor` with a Cursor key.

### 12. Hydraulic network simulator
Real leak data from NWC is not available, so AquaWatch builds a 5-zone water network with the WNTR hydraulic simulator and injects 40 leaks (sudden bursts and slowly growing leaks) over 120 days. A second version adds supply lock-offs and refills. The simulator knows exactly where each leak was, which is what makes honest scoring possible (`simulate.py`).

### 13. BattLeDIM 2020, LeakDB, and Halifax DMA
AquaWatch is tested on **BattLeDIM** (L-Town; ASCE special collection related work) and on the **LeakDB** Hanoi demo pack. Both runs use **AquaWatch’s own detectors** on network-aggregate flow/pressure — not the official BattLeDIM leaderboard scorer, not ASCE competitor algorithms, and not LeakDB’s MATLAB scorer. The honest BattLeDIM finding: with one meter for a whole town, no detector reliably beats random alarms, because the leaks are too small compared with the town's total flow. See `docs/BATTLEDIM.md` and `docs/LEAKDB.md`.

**Halifax DMA1** (4TU) adds an unlabelled real-DMA check: alarm density only, not “leaks caught”. See `docs/HALIFAX.md`.

### 14. Zone sizing study
How small must a metered zone be for the AI to find leaks? Simulating zones of 10–200 m³/h with leaks of 2–10 m³/h gives a rule of thumb: keep zones to about **5 times the smallest leak you need to catch within a day**. Leaks under 10% of zone inflow are mostly missed by every method.

### 15. Operational store, scoring job and crew workflow
Beyond the demo, AquaWatch can run like a service: readings are loaded into a local SQLite store with data-quality checks, an hourly scoring job runs the detectors on new data and opens or extends incidents, and a crew workflow moves each incident through NEW → acknowledged → field check → CLOSED, with every step recorded (`aquawatch replay`, `score`, `status`, `incidents`).

### 16. AI-assisted development
The team also uses AI to build AquaWatch: AI coding agents (the Cursor agent and others) write and review code, tests and docs. They work under written project rules in `AGENTS.md` and hard limits in `.cursor/cli.json`: no training on labels, no tuning on the test data, no overstated claims, no secrets, and all tests must pass.

### 17. IWA NRW / UARL / ILI planning metrics
`aquawatch nrw` and an Insights expander show non-revenue water, unavoidable annual real losses (UARL) and the Infrastructure Leakage Index (ILI) from documented demo volumes or user inputs. These are **planning language** on illustrative numbers — not a claim of water saved, and not NWC data (`nrw.py`).

### 18. Optional LDIM runner
`aquawatch ldim` runs selected detectors through LDIMBenchmark-compatible wrappers on prepared BattLeDIM files. The upstream package cannot be co-installed today (pandas / WNTR pin conflicts); AquaWatch ships a local stand-in with the same interface (`ldim_adapter.py`).

### 19. Plain report summaries, crew briefs, priority, and optional Explain
Warnings and the Metrics scorecard always get a **local** plain-language summary (`plain_report.py`) with no network call. Each selected warning also gets a **local crew brief**. **At a glance** shows a **who goes first** priority brief from estimated extra water. With a Grok API key, **Explain** / **Draft crew note** / **Explain priority** (buttons only) or `aquawatch evaluate --explain` rewrite those texts with RAG-grounded prompts; numbers must not be invented, and the LLM does not predict which warnings are real leaks. Offline demos still get the local briefs.

### 20. Isolation Forest + neighbours
An experimental Isolation Forest that adds the **mean flow deviation of other zones at the same hour** (label-free shared-network signal). It is selectable in the app and included in evaluation; the default method remains the flow + pressure rule unless this variant clearly wins on both leaks caught and false alarms.

### 21. Investigation brief (visit order + why reported)
**At a glance** always builds a local **investigation brief**: zone visit order by estimated extra water, plus “why reported” for the top warnings using episode stats (peak flow rise, mean pressure change, duration, method). Optional **Investigation brief with AI** rewrites that pack with Grok + RAG. Grok does **not** create or drop alarms — detectors stay local.

### 22. Learned forecast of normal flow
An optional profile (`--profile forecast`) replaces the median "normal" with a gradient-boosting forecast that also learns shared demand across zones (and season, given a year of history). It never uses the zone's own recent flow, so a leak cannot become the new normal, and it never reads labels. In walk-forward tests it gave large gains in places (CUSUM caught 23 of 25 leaks instead of 18 under intermittent supply; the vote had 60% fewer false alarms on the simulated network) but made Isolation Forest worse elsewhere, so it is not the default. Its main value would show on real data with shared demand and seasons. See [FORECAST.md](FORECAST.md) (`forecast.py`).

## 4. How much does AquaWatch use AI? Self-score: 6 / 10

**Where AI is central:**
- The Isolation Forest is a real machine-learning model, trained without labels, and it drives detection in the AI, persistence and vote methods.
- The whole system is built around learning normal behaviour from data rather than fixed thresholds.
- The app has a working large-language-model assistant that explains the project and the warnings on screen.
- AI coding agents were used throughout development, under strict rules.

**Why not higher (honestly):**
- On our simulated data, the AI **did not beat** the simplest good rule on its own: the flow + pressure rule caught 19 of 21 test leaks at 0.4 false alarms per zone-week; the Isolation Forest caught 18 of 21 at 0.9 (and higher alarm density). So the app's default method is a rule, and the AI's best result comes from the vote, where it works with the rules (21 of 21 on the same split).
- The AI uses few features (flow and pressure deviation, plus 6- and 24-hour flow trends or neighbour-zone flow in experimental variants) and one model type. The neighbour variant is selectable; it is not the app default.
- The chat assistant explains and runs checks, but it does not make detection decisions.
- Everything is tested on simulated data only.

We chose to report this honestly rather than claim the AI is better than it is: the evaluation framework exists precisely so that the AI has to earn its place against simpler methods.

**What would raise the score:**
- Stronger neighbour / network features and time of day if they beat the rules on walk-forward tests.
- Try stronger time-series models (for example an LSTM autoencoder or a forecasting model) and keep whichever beats the rules in walk-forward tests.
- Grounded Explain and optional AI crew-note drafts are already in the app (a person still decides; no leak prediction).
- Test on real, anonymised zone data from a utility pilot.
