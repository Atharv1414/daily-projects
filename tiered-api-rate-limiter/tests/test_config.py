import pytest

from api_rate_limiter import config
from api_rate_limiter.config import ConfigError, hash_key, parse


def minimal(**overrides):
    data = {
        "costs": {"read": 1, "search": 5},
        "plans": {"free": {"rules": [{"name": "burst", "algorithm": "gcra", "limit": 10, "window": 1}]}},
        "keys": {hash_key("k1"): {"client": "c1", "plan": "free"}},
    }
    data.update(overrides)
    return data


def test_packaged_default_config_is_valid():
    settings = config.load()
    assert set(settings.plans) == {"free", "pro", "partner"}
    assert settings.cost_of("journeys") == 5
    assert settings.client_for("demo-pro-key").plan == "pro"
    assert settings.client_for("not-a-key") is None
    assert settings.plans["free"].rules[0].policy == "10;w=1"


def test_load_from_file_and_invalid_toml(tmp_path):
    good = tmp_path / "plans.toml"
    good.write_text(
        '[costs]\nread = 1\n[plans.basic]\nrules = [{ name = "m", algorithm = "fixed_window", '
        "limit = 3, window = 60 }]\n",
        encoding="utf-8",
    )
    assert config.load(good).plans["basic"].rules[0].algorithm.limit == 3
    bad = tmp_path / "bad.toml"
    bad.write_text("[plans\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid TOML"):
        config.load(bad)


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"plans": {}}, "at least one plan"),
        ({"plans": {"free": {"rules": []}}}, "no rules"),
        ({"plans": {"free": {"rules": [{"name": "x", "algorithm": "gcra"}]}}}, "missing"),
        (
            {"plans": {"free": {"rules": [{"name": "x", "algorithm": "nope", "limit": 1, "window": 1}]}}},
            "unknown algorithm",
        ),
        (
            {
                "plans": {
                    "free": {
                        "rules": [
                            {"name": "x", "algorithm": "gcra", "limit": 10, "window": 1},
                            {"name": "x", "algorithm": "gcra", "limit": 10, "window": 60},
                        ]
                    }
                }
            },
            "duplicate",
        ),
        ({"costs": {"search": 11}}, "could never succeed"),
        ({"costs": {"refund": -1}}, "negative"),
        ({"keys": {hash_key("k"): {"client": "c", "plan": "gold"}}}, "unknown plan"),
    ],
)
def test_invalid_configs_are_rejected_at_load_time(overrides, message):
    with pytest.raises(ConfigError, match=message):
        parse(minimal(**overrides))


def test_unknown_operation_cost_is_an_error():
    with pytest.raises(ConfigError, match="no cost"):
        parse(minimal()).cost_of("delete")


def test_keys_are_matched_by_hash_case_insensitively():
    digest = hash_key("secret").upper()
    settings = parse(minimal(keys={digest: {"client": "c", "plan": "free"}}))
    assert settings.client_for("secret").client_id == "c"
