"""B3: persistence features, the vote detector and the ablation command."""

from __future__ import annotations

import pandas as pd
import pytest

from aquawatch import config, walkforward
from aquawatch.cli import main
from aquawatch.data_loader import chronological_split, load_sensor_csv
from aquawatch.detectors import Vote
from aquawatch.model import add_persistence_features
from aquawatch.pipeline import prepare
from aquawatch.settings import get_settings


def _frame(values: list[float], start: str) -> pd.DataFrame:
    ts = pd.date_range(start, periods=len(values), freq="h")
    return pd.DataFrame({"zone": "A", "timestamp": ts, "flow_rel_dev": values})


def test_persistence_features_use_only_the_past():
    history = _frame([0.0] * 24, "2026-01-01")
    frame = _frame([0.0] * 10 + [1.0] * 14, "2026-01-02")
    add_persistence_features(history, frame)
    assert frame["flow_dev_6h"].iloc[:10].eq(0).all()  # nothing leaks back from later hours
    assert frame["flow_dev_6h"].iloc[15] == pytest.approx(1.0)  # 6 h after the step, fully high
    assert 0 < frame["flow_dev_24h"].iloc[15] < 1  # 24 h mean still rising
    assert history["flow_dev_24h"].notna().iloc[6:].all()


@pytest.fixture(scope="module")
def prepared():
    df = load_sensor_csv(config.SIM_CSV)
    train, test = chronological_split(df, get_settings().dataset("simulated").cutoff)
    return prepare(train, test)


def test_vote_needs_agreement_and_a_current_alarm(prepared):
    vote = Vote().fit(prepared.healthy_train)
    frame = prepared.later
    member_alarms = pd.concat([m.alarms(frame) for m in vote.members], axis=1)
    alarms = vote.alarms(frame)
    assert alarms.sum() > 0
    # Every vote alarm has at least one member alarming in that same hour ...
    assert (member_alarms[alarms == 1].sum(axis=1) >= 1).all()
    # ... and at least k members agreeing within the window.
    assert (vote.score(frame)[alarms == 1] >= get_settings().voting.k).all()
    assert vote.score(frame).max() <= len(vote.members)


def test_ablation_command_prints_each_ingredient(monkeypatch, capsys):
    from aquawatch.detectors import FlowRule, IsolationForestFlowOnly

    monkeypatch.setattr(walkforward, "ablation_detectors", lambda: (IsolationForestFlowOnly, FlowRule))
    assert main(["ablation", "--dataset", "simulated"]) == 0
    out = capsys.readouterr().out
    assert "Ablation on simulated" in out
    assert "Isolation Forest (flow only)" in out and "Simple flow rule" in out
