# 2-minute live demo script

**Owner:** Mahatma Williams  
**Backup presenter:** Nathanael Coote  

Keep it under 2 minutes. Run `aquawatch demo prepare` once on the presentation laptop before you go on stage, then `aquawatch demo check`.

## Spoken script (Mahatma)

1. **Setup (10 sec):**  
   “AquaWatch is a student research prototype using **simulated** zone flow and pressure readings.”

2. **Normal (20 sec):**  
   Open **Overview**. Point at the monitoring window and **Incidents flagged**. Say the sidebar shows **Using saved results** so nothing trains live.

3. **Unusual pattern (30 sec):**  
   Open the **Try it** tab. Leave Zone 01, leak size **10%**, duration **24 h**, pressure drop on. Click **Inject and compare**.

4. **Alert (40 sec):**  
   Point at **After → Flagged for investigation**, the plain-language reason, estimated extra water, and the shaded inject band on the chart. Optionally open **Metrics** and read one line of “Does the AI beat the simple rule?”

5. **Honest limit (20 sec):**  
   “This flags a pattern for investigation. It does **not** confirm a leak, locate a pipe, or prove real water savings. A 1% leak is usually missed — that is an honest limit.”

## Click path

1. `aquawatch demo prepare` (once) then `python -m streamlit run app.py`
2. Dataset: **Simulated network (WNTR, 120 days, 40 leaks)** (default)
3. Tab **Try it** → Inject and compare (defaults are fine)
4. Tab **Metrics** → skim the AI-vs-rule paragraph; expander **How the AI works** if a judge asks

## Backup if live app fails

- Pitch deck slides 3–5  
- Screenshots of Overview / Try it / Alerts / Chart / Metrics  
- Pre-recorded video (issue R7)  
