import os
import stat

import pytest

from ae_admission_mlops.exceptions import IntegrityError, RegistryError
from ae_admission_mlops.registry import ModelRegistry


@pytest.fixture
def registry(tmp_path):
    return ModelRegistry(tmp_path / "registry", clock=lambda: "2026-01-01T00:00:00+00:00")


def test_register_and_load_round_trip(registry):
    entry = registry.register(
        {"weights": [1, 2, 3]}, {"model_kind": "toy"}, {"reference_sample.csv": b"a,b\n1,2\n"}
    )
    assert entry.version.startswith("v0001-")
    assert registry.load(entry.version) == {"weights": [1, 2, 3]}
    assert registry.read_file(entry.version, "reference_sample.csv") == b"a,b\n1,2\n"
    assert entry.metadata["model_kind"] == "toy"
    assert [v.version for v in registry.versions()] == [entry.version]


def test_registered_files_are_read_only(registry):
    entry = registry.register({"x": 1}, {})
    for name in ("model.pkl", "metadata.json"):
        mode = (entry.path / name).stat().st_mode
        assert not mode & stat.S_IWUSR


def test_versions_cannot_be_overwritten(registry, monkeypatch):
    entry = registry.register({"x": 1}, {})
    monkeypatch.setattr(registry, "_next_number", lambda: 1)
    # Same content -> same hash -> same directory name: must be refused.
    with pytest.raises(RegistryError, match="immutable"):
        registry.register({"x": 1}, {})
    assert registry.load(entry.version) == {"x": 1}


def test_tampered_model_is_refused(registry):
    entry = registry.register({"x": 1}, {})
    path = entry.path / "model.pkl"
    os.chmod(path, stat.S_IWUSR | stat.S_IRUSR)
    path.write_bytes(path.read_bytes() + b"tamper")
    with pytest.raises(IntegrityError):
        registry.load(entry.version)


def test_alias_changes_are_audited_and_rollback_restores_previous(registry):
    first = registry.register({"v": 1}, {}).version
    second = registry.register({"v": 2}, {}).version
    registry.set_alias("champion", first, reason="initial")
    registry.set_alias("champion", second, reason="better")
    assert registry.alias("champion") == second
    restored = registry.rollback("champion", reason="live AUROC dropped")
    assert restored == first
    assert registry.alias("champion") == first
    events = [e for e in registry.audit_log() if e["event"] == "alias"]
    assert [e["version"] for e in events] == [first, second, first]
    assert events[-1]["reason"].startswith("rollback")
    with pytest.raises(RegistryError, match="no earlier version"):
        registry.rollback("champion", reason="again")


def test_repeated_rollbacks_walk_back_through_history(registry):
    v1, v2, v3 = (registry.register({"v": i}, {}).version for i in range(3))
    for version in (v1, v2, v3):
        registry.set_alias("champion", version, reason="promoted")
    assert registry.rollback("champion", reason="first") == v2
    assert registry.rollback("champion", reason="second") == v1
    assert registry.alias_stack("champion") == [v1]


def test_rollback_needs_history(registry):
    only = registry.register({"v": 1}, {}).version
    with pytest.raises(RegistryError, match="not set"):
        registry.rollback("champion", reason="x")
    registry.set_alias("champion", only, reason="initial")
    with pytest.raises(RegistryError, match="no earlier version"):
        registry.rollback("champion", reason="x")


def test_unknown_versions_are_rejected(registry):
    with pytest.raises(RegistryError):
        registry.get("v9999-deadbeef")
    with pytest.raises(RegistryError):
        registry.set_alias("champion", "v9999-deadbeef", reason="typo")
