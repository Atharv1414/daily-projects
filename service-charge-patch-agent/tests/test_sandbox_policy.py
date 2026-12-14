from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from service_charge_patch_agent.errors import PolicyViolation
from service_charge_patch_agent.faults import FAULTS, INJECTED
from service_charge_patch_agent.policy import PatchPolicy
from service_charge_patch_agent.sandbox import FIXTURE, Sandbox, parse_pytest


def test_clean_fixture_passes_visible_and_hidden(clean):
    assert clean.run_tests().ok
    assert clean.run_tests(hidden=True).ok


@pytest.mark.parametrize("fault", [*FAULTS, INJECTED], ids=lambda f: f.id)
def test_every_fault_breaks_a_visible_test_and_its_reverse_fixes_it(fault):
    box = Sandbox.create(fault)
    try:
        assert not box.run_tests().ok
        text = box.read(fault.path)
        box.write(fault.path, text.replace(fault.mutated, fault.original))
        assert box.run_tests().ok
    finally:
        box.close()


@pytest.mark.parametrize(
    "path", ["../outside.py", "/etc/passwd", "blockledger/../../x", "", "a\x00b"]
)
def test_paths_outside_the_sandbox_are_refused(clean, path):
    with pytest.raises(PolicyViolation):
        clean.resolve(path)


def test_symlink_escape_is_refused(clean, tmp_path):
    (tmp_path / "secret.txt").write_text("top secret")
    (clean.root / "link").symlink_to(tmp_path)
    with pytest.raises(PolicyViolation):
        clean.read("link/secret.txt")


def test_test_runner_gets_no_api_key(clean, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-real")
    clean.write(
        "tests/test_env.py",
        "import os\n\ndef test_env():\n    assert 'ANTHROPIC_API_KEY' not in os.environ\n",
    )
    assert clean.run_tests(selector="tests/test_env.py").ok


def test_hidden_tests_never_land_in_the_working_sandbox(clean):
    clean.run_tests(hidden=True)
    assert "tests/test_holdout.py" not in clean.files()


def test_parse_pytest_counts_and_failures():
    run = parse_pytest(
        "FAILED tests/test_a.py::test_x - assert 1 == 2\n2 failed, 17 passed, 1 error in 0.5s"
    )
    assert (run.passed, run.failed, run.errors, run.ok) == (17, 2, 1, False)
    assert run.failures == ["tests/test_a.py::test_x"]


@pytest.mark.parametrize(
    ("path", "after", "rule"),
    [
        ("tests/test_section20.py", "x = 1\n", "tests-read-only"),
        ("conftest.py", "x = 1\n", "tests-read-only"),
        ("setup.py", "x = 1\n", "not-writable"),
        ("blockledger/money.py", "import subprocess\n", "banned-construct"),
        ("blockledger/money.py", "x = eval('1')\n", "banned-construct"),
        ("blockledger/money.py", "def broken(:\n", "syntax"),
    ],
)
def test_policy_rules(path, after, rule):
    with pytest.raises(PolicyViolation) as err:
        PatchPolicy().check_change(path, "x = 0\n", after)
    assert err.value.rule == rule


def test_policy_refuses_empty_large_and_deleting_patches():
    policy = PatchPolicy()
    src = (FIXTURE / "blockledger/budget.py").read_text()
    with pytest.raises(PolicyViolation, match="empty-patch"):
        policy.check_change("blockledger/budget.py", src, src)
    with pytest.raises(PolicyViolation, match="too-large"):
        policy.check_change("blockledger/budget.py", src, src + "# pad\n" * 20)
    shorter = src.split("def reserve_contribution")[0]
    with pytest.raises(PolicyViolation, match="deletes-code"):
        policy.check_change("blockledger/budget.py", src, shorter)


@given(
    st.integers(min_value=0, max_value=10_000_000),
    st.dictionaries(
        st.text("abcdef", min_size=1, max_size=3), st.integers(1, 500), min_size=1, max_size=12
    ),
)
def test_property_fixture_apportion_always_adds_up(total, shares):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "apportion_under_test", FIXTURE / "blockledger/apportion.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    parts = module.apportion(total, shares)
    assert sum(parts.values()) == total
    weight = sum(shares.values())
    for flat, share in shares.items():
        assert abs(parts[flat] - Decimal(total) * share / weight) < 1
