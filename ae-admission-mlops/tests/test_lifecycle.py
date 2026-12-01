import json

import pandas as pd

from ae_admission_mlops.lifecycle import run_lifecycle, summarise
from ae_admission_mlops.registry import ModelRegistry
from ae_admission_mlops.reporting import write_report


def test_lifecycle_end_to_end(small_settings, tmp_path):
    result = run_lifecycle(small_settings, "2026-06", "2026-09")
    frame = result.as_frame()
    assert list(frame["month"]) == ["2026-06", "2026-07", "2026-08", "2026-09"]
    # 2026-08 is gated on July, the month NEWS2 went missing: the retrain must be skipped.
    august = frame.set_index("month").loc["2026-08"]
    assert august["gate"] == "skipped"
    assert "2026-07" in august["excluded_months"]
    # July itself is served with a missing-data alert.
    assert "news2" in frame.set_index("month").loc["2026-07", "missing_jumps"]
    # September trains without July's broken data.
    registry = ModelRegistry(small_settings.registry_dir)
    september = frame.set_index("month").loc["2026-09"]
    meta = registry.get(september["candidate"]).metadata
    assert "2026-07" not in meta["train_months"]
    assert meta["gate"]["checks"]
    assert registry.alias("champion") is not None
    assert (frame["live_auroc"].dropna() > 0.8).all()

    summary = write_report(result, tmp_path / "reports")
    assert summary == summarise(result)
    saved = json.loads((tmp_path / "reports" / "lifecycle.json").read_text())
    assert len(saved["months"]) == 4
    assert (tmp_path / "reports" / "live_performance.png").stat().st_size > 10_000
    assert "| 2026-08 |" in (tmp_path / "reports" / "lifecycle.md").read_text()


def test_every_candidate_is_registered_with_a_fingerprint(small_settings):
    result = run_lifecycle(small_settings, "2026-02", "2026-03")
    registry = ModelRegistry(small_settings.registry_dir)
    versions = registry.versions()
    assert len(versions) == 2
    fingerprints = {v.metadata["train_fingerprint"] for v in versions}
    assert len(fingerprints) == 2  # rolling window -> different training data
    assert isinstance(result.as_frame(), pd.DataFrame)
