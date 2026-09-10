from datetime import timedelta

import pytest

from myfitnesspal_mcp import config


def test_account_key_is_normalized_and_does_not_expose_username():
    key = config.account_key("  ExampleUser ")
    assert key == config.account_key("exampleuser")
    assert "example" not in key
    assert len(key) == 64


@pytest.mark.parametrize("value", ["0", "-1", "3651", "nope"])
def test_sync_days_rejects_invalid_values(monkeypatch, value):
    monkeypatch.setenv("MFP_SYNC_DAYS", value)
    with pytest.raises(ValueError, match="MFP_SYNC_DAYS"):
        config.sync_days()


@pytest.mark.parametrize("value", ["0", "-1", "301", "nope"])
def test_request_timeout_rejects_invalid_values(monkeypatch, value):
    monkeypatch.setenv("MFP_REQUEST_TIMEOUT", value)
    with pytest.raises(ValueError, match="MFP_REQUEST_TIMEOUT"):
        config.request_timeout()


def test_cache_policy_defaults(monkeypatch):
    for name in (
        "MFP_CACHE_TODAY_TTL_MINUTES",
        "MFP_CACHE_RECENT_DAYS",
        "MFP_CACHE_RECENT_TTL_HOURS",
        "MFP_CACHE_AUTO_REFRESH_DAYS",
        "MFP_CACHE_HISTORICAL_TTL_HOURS",
    ):
        monkeypatch.delenv(name, raising=False)

    policy = config.cache_policy()

    assert policy.today_ttl == timedelta(minutes=60)
    assert policy.recent_days == 2
    assert policy.recent_ttl == timedelta(hours=2)
    assert policy.auto_refresh_days == 7
    assert policy.historical_ttl == timedelta(hours=24)


def test_cache_policy_accepts_custom_values_and_zero_ttls(monkeypatch):
    monkeypatch.setenv("MFP_CACHE_TODAY_TTL_MINUTES", "0")
    monkeypatch.setenv("MFP_CACHE_RECENT_DAYS", "3")
    monkeypatch.setenv("MFP_CACHE_RECENT_TTL_HOURS", "0.5")
    monkeypatch.setenv("MFP_CACHE_AUTO_REFRESH_DAYS", "10")
    monkeypatch.setenv("MFP_CACHE_HISTORICAL_TTL_HOURS", "48")

    policy = config.cache_policy()

    assert policy.today_ttl == timedelta(0)
    assert policy.recent_days == 3
    assert policy.recent_ttl == timedelta(minutes=30)
    assert policy.auto_refresh_days == 10
    assert policy.historical_ttl == timedelta(hours=48)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MFP_CACHE_TODAY_TTL_MINUTES", "-1"),
        ("MFP_CACHE_TODAY_TTL_MINUTES", "nope"),
        ("MFP_CACHE_RECENT_TTL_HOURS", "nan"),
        ("MFP_CACHE_RECENT_TTL_HOURS", "1e300"),
        ("MFP_CACHE_HISTORICAL_TTL_HOURS", "inf"),
        ("MFP_CACHE_RECENT_DAYS", "0"),
        ("MFP_CACHE_RECENT_DAYS", "1.5"),
        ("MFP_CACHE_AUTO_REFRESH_DAYS", "3651"),
    ],
)
def test_cache_policy_rejects_invalid_values(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name):
        config.cache_policy()


def test_cache_policy_rejects_reversed_day_boundaries(monkeypatch):
    monkeypatch.setenv("MFP_CACHE_RECENT_DAYS", "8")
    monkeypatch.setenv("MFP_CACHE_AUTO_REFRESH_DAYS", "7")
    with pytest.raises(ValueError, match="MFP_CACHE_AUTO_REFRESH_DAYS"):
        config.cache_policy()


def test_database_paths_are_account_specific(tmp_path, monkeypatch):
    monkeypatch.setenv("MFP_MCP_DATA_DIR", str(tmp_path))
    alice = config.database_path("Alice")
    bob = config.database_path("Bob")
    assert alice != bob
    assert alice.name == bob.name == "data.db"
    assert config.legacy_database_path() == tmp_path / "data.db"
