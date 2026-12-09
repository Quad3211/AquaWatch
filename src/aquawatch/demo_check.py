"""AppTest safety check for the live demo (guide R6 helper)."""

from __future__ import annotations

import time
from pathlib import Path

from aquawatch import config
from aquawatch.demo import BUILTIN
from aquawatch.metrics import METHODS

INJECT_LABEL = "Add the leak and check"
# One of these must appear after the click (see the Try it tab in app.py).
INJECT_ANSWERS = ("Flagged for investigation", "Not flagged")


def run_demo_check() -> int:
    """Load every built-in dataset, switch detectors, run one inject; print timings."""
    from streamlit.testing.v1 import AppTest

    root = Path(config.PROJECT_ROOT)
    app = root / "app.py"
    failures: list[str] = []
    print(f"AquaWatch demo check ({app})")

    started = time.perf_counter()
    at = AppTest.from_file(str(app), default_timeout=300).run()
    cold_s = time.perf_counter() - started
    print(f"  cold start (default dataset): {cold_s:.1f}s")
    if at.exception:
        failures.append(f"cold start exception: {at.exception}")
    if at.error:
        failures.append(f"cold start error: {[e.value for e in at.error]}")
    banner_ok = any(config.SIMULATED_DATA_BANNER in str(getattr(w, "value", w)) for w in at.warning)
    if not banner_ok:
        # st.warning may surface as markdown/text in some Streamlit versions
        blob = " ".join(str(x) for x in [*at.warning, *at.markdown, *at.title])
        banner_ok = config.SIMULATED_DATA_BANNER in blob
    if not banner_ok:
        failures.append("simulated-data banner missing on cold start")

    # Radio options use short sidebar_label values (see app.DATASETS), not BUILTIN["label"].
    sidebar_labels = {str(info["sidebar_label"]) for info in BUILTIN.values()}
    for label in at.sidebar.radio[0].options:
        if label not in sidebar_labels:
            continue
        t0 = time.perf_counter()
        at.sidebar.radio[0].set_value(label).run()
        load_s = time.perf_counter() - t0
        print(f"  dataset {label!r}: {load_s:.1f}s")
        if at.exception:
            failures.append(f"{label}: exception {at.exception}")
            continue
        if at.error:
            failures.append(f"{label}: error {[e.value for e in at.error]}")
        for detector in METHODS:
            at.sidebar.selectbox[0].set_value(detector).run()
            if at.exception or at.error:
                failures.append(f"{label} / {detector}: {at.exception or [e.value for e in at.error]}")
                break

    # One inject on the default simulated path (Try it tab). This is the live demo's
    # before-and-after moment, so a missing button or a missing answer is a failure.
    sim_label = str(BUILTIN["simulated"]["sidebar_label"])
    at.sidebar.radio[0].set_value(sim_label).run()
    inject_btn = next((b for b in at.button if b.label == INJECT_LABEL), None)
    if inject_btn is None:
        failures.append(f"inject: no {INJECT_LABEL!r} button on the Try it tab")
    else:
        t0 = time.perf_counter()
        inject_btn.click().run()
        print(f"  inject click: {time.perf_counter() - t0:.1f}s")
        if at.exception or at.error:
            failures.append(f"inject: {at.exception or [e.value for e in at.error]}")
        else:
            shown = " ".join(str(m.value) for m in at.markdown)
            if not any(answer in shown for answer in INJECT_ANSWERS):
                failures.append("inject: the app showed no before/after answer after the click")

    warm_t0 = time.perf_counter()
    at.sidebar.radio[0].set_value(sim_label).run()
    warm_s = time.perf_counter() - warm_t0
    print(f"  warm re-select simulated: {warm_s:.1f}s")

    if failures:
        print("FAILED:")
        for line in failures:
            print(f"  - {line}")
        return 1
    print("OK: no exceptions; banner present; detectors and datasets exercised.")
    print(f"Timings: cold={cold_s:.1f}s warm={warm_s:.1f}s")
    return 0


__all__ = ["INJECT_ANSWERS", "INJECT_LABEL", "run_demo_check"]
