# Pitch + live demo script (Streamlit-first)

**Full Word briefing pack** (spoken script + methods, data, AI, limits): [`AquaWatch_Demo_Script.docx`](AquaWatch_Demo_Script.docx) — regenerate with `python scripts/_write_demo_script_docx.py` (also writes to Downloads, including `AquaWatch_Demo_Script_v2.docx`).

**Presenter:** Mahatma Williams · **Backup:** Nathanael Coote  
**Primary surface:** the **Streamlit app** (not the PowerPoint). Keep the deck closed unless the app fails.  
**App prep (once on the laptop):** `aquawatch demo prepare` then `aquawatch demo check` then `python -m streamlit run app.py`  
**Sidebar:** Data = **Simulated network** · Method = **Flow + pressure rule** (default) · wait until it says saved/precomputed scores, not “Training live”.

Total spoken time: **about 3½–4 minutes**, all on Streamlit. Cut optional lines if tight.

---

## Full talk track (word-for-word) — while on the app

### Open — title while At a glance is visible (~20 sec)

*(Browser on Streamlit. Point at the simulated-data banner.)*

“We’re Group 13. **AquaWatch Jamaica** is a student research prototype. You’re looking at the live app — not slides. It watches **simulated** zone flow and pressure, and flags unusual patterns so a crew knows **where to investigate first**. An alert means investigate — **not** that a leak is confirmed. Not endorsed by NWC.”

### Stay on At a glance — problem + what you see (~45 sec)

“Jamaica’s water utility reports very high **non-revenue water** — about **seventy-four percent** in the regulator’s FY 2024/25 figure. That number is not ‘leaks only’; it also includes theft, meter issues, and unbilled use. Ops already use DMAs and field checks. Our question: can software turn zone readings into a **short ranked list** of places worth checking first?

**At a glance** answers that for one window: one sentence summary, how many warnings, estimated extra water, and traffic-light cards — go first, check soon, or looks normal.  
*(Optional if time: open **Investigation brief**.)*  
That brief is visit order plus why the top warnings were reported — still investigate, not confirmed.”

### What it does — still At a glance, then optionally Warnings (~30 sec)

“Behind this screen AquaWatch learns each zone’s **normal** pattern — by hour, weekday and weekend — **without** leak labels. It scores new hours with simple rules **and** an Isolation Forest, masks supply lock-offs and dead meters, then ranks warnings with plain-language reasons.  
*(Optional click: **Warnings** tab — show one reason line, then return.)*  
Ask AquaWatch chat only explains docs and what’s on screen — it does **not** detect leaks.”

### Evidence in one breath (~15 sec)

“We don’t rely on the old fourteen-day CSV alone. The main test is a **hundred-and-twenty-day** hydraulic simulation: five zones, forty leaks, twenty-one scored in the held-out window. Labels are evaluation-only — tests enforce that.”

### Live click — Try a pretend leak (~40 sec)

*(Click **Try a pretend leak**.)*

“**Try a pretend leak.** I’ll leave the defaults — about ten percent extra flow, twenty-four hours, pressure down.  
*(Click **Add the leak and check**.)*  
**After:** flagged for investigation — with a plain reason and estimated extra water. That’s the live demo moment: new pattern in, warning out.”

### How well it works — honest numbers (~30 sec)

*(Click **How well it works**.)*

“**How well it works.** On that held-out window, event-level: the default **flow-plus-pressure rule** caught **nineteen of twenty-one** leaks at about **point-four** false alarms per zone-week. The **Isolation Forest** caught **eighteen of twenty-one** but with **more** false alarms. The **vote** of AI plus rules caught **all twenty-one**. Random alarms with the same budget as the AI also ‘caught’ eighteen — so we never quote catch rate alone. Honest takeaway: on this simulation the simple rule beats AI alone; the vote is strongest. The app default stays the rule.”

### Close (~10 sec)

“AquaWatch flags unusual patterns for investigation. It does not confirm a leak, find the pipe, or prove real water savings. Thank you — questions welcome.”

---

## Ultra-short backup (under 2 minutes, still on Streamlit)

If time is cut: open banner one line → pretend leak click → How well it works one line (19/21 rule, 18/21 AI, vote 21/21, random caveat) → “investigate, not confirmed.”

---

## Click checklist (stage)

1. `aquawatch demo prepare` then `aquawatch demo check` then Streamlit  
2. Dataset: **Simulated network** · Method: **Flow + pressure rule**  
3. Warm the **Try a pretend leak** tab once before you present (wait until inject is ready)  
4. Tabs: **At a glance** → **Try a pretend leak** → **How well it works** (optional: Investigation brief, Warnings)  
5. Do **not** open the PowerPoint unless Streamlit fails  
6. If app fails: `docs/screenshots/` + this script’s numbers from memory (or optional pre-recorded video, Guide R7)

## Pitch-safe lines (memorise)

**Can say:** investigate unusual patterns · simulated / named benchmark numbers · complements field checks · no labels in training.  
**Cannot say:** leak confirmed · pipe located · real m³ saved · beats NWC/Miya · official BattLeDIM/LeakDB leaderboard.
