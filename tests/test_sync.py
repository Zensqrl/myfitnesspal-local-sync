import datetime

import pytest
from myfitnesspal.exceptions import MyfitnesspalLoginError

from myfitnesspal_mcp import config, sync

TODAY = datetime.date(2026, 7, 8)
NOW = datetime.datetime(2026, 7, 8, 12, tzinfo=datetime.timezone.utc)
CACHE_ENV_VARS = (
    "MFP_CACHE_TODAY_TTL_MINUTES",
    "MFP_CACHE_RECENT_DAYS",
    "MFP_CACHE_RECENT_TTL_HOURS",
    "MFP_CACHE_AUTO_REFRESH_DAYS",
    "MFP_CACHE_HISTORICAL_TTL_HOURS",
)


@pytest.fixture(autouse=True)
def default_cache_policy(monkeypatch):
    for name in CACHE_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


def mark_complete(store, day, fetched_at):
    for component in ("nutrition_diary", "note", "measurements"):
        store.mark_component(
            day.isoformat(), component, complete=True, fetched_at=fetched_at
        )


def test_first_number_prefers_first_present_key():
    assert sync.first_number({"carbohydrates": 10}, "carbohydrates", "carbs") == 10.0
    assert sync.first_number({"carbs": 5}, "carbohydrates", "carbs") == 5.0
    assert sync.first_number({}, "carbohydrates", "carbs") is None


@pytest.mark.parametrize(
    ("age_days", "expected"),
    [
        (0, datetime.timedelta(hours=1)),
        (1, datetime.timedelta(hours=2)),
        (2, datetime.timedelta(hours=2)),
        (3, datetime.timedelta(hours=24)),
        (7, datetime.timedelta(hours=24)),
        (8, None),
        (-1, datetime.timedelta(hours=1)),
    ],
)
def test_cache_ttl_scales_with_day_age(age_days, expected):
    day = TODAY - datetime.timedelta(days=age_days)
    assert sync.cache_ttl(day, TODAY, config.cache_policy()) == expected


class FakeEntry:
    def __init__(self, name, totals):
        self.name = name
        self.totals = totals


class FakeMeal:
    def __init__(self, name, entries):
        self.name = name
        self.entries = entries


class FakeDay:
    def __init__(self):
        self.totals = {"calories": 2100, "protein": 150, "carbohydrates": 200, "fat": 70}
        self.goals = {"calories": 2200}
        self.water = 750
        self.meals = [
            FakeMeal("breakfast", [FakeEntry("Oats", {"calories": 300, "protein": 10})]),
            FakeMeal("lunch", []),
        ]


class FakeNoteResponse:
    def __init__(self, body):
        self._body = body

    def json(self):
        return {"item": {"body": self._body}}

    def raise_for_status(self):
        pass


class FakeNoteSession:
    def __init__(self, body):
        self.body = body

    def get(self, url, **kwargs):
        return FakeNoteResponse(self.body)


class FakeSyncClient:
    BASE_URL_SECURE = "https://www.myfitnesspal.com/"

    def __init__(self, note_body="today felt great"):
        self.fetched = []
        self.weights = {}
        self.access_token = "fake-token"
        self.user_id = "user-1"
        self.effective_username = "tester"
        self.session = FakeNoteSession(note_body)

    def get_date(self, day):
        self.fetched.append(day)
        return FakeDay()

    def get_measurements(self, kind, earliest):
        self.measurements_earliest = earliest
        return {day: value for day, value in self.weights.items() if day >= earliest}


def test_refresh_day_populates_store(store):
    client = FakeSyncClient()
    sync.refresh_day(store, client, TODAY)
    nutrition = store.nutrition(TODAY.isoformat())
    assert nutrition["calories"] == 2100.0
    assert nutrition["carbs"] == 200.0
    assert nutrition["water_ml"] == 750.0
    assert nutrition["goal_calories"] == 2200.0
    entries = store.diary(TODAY.isoformat())
    assert entries == [
        {
            "meal": "Breakfast",
            "name": "Oats",
            "calories": 300.0,
            "protein": 10.0,
            "carbs": None,
            "fat": None,
        }
    ]
    assert store.note(TODAY.isoformat()) == "today felt great"


def test_poll_fetches_today_once_each_call(store, monkeypatch):
    client = FakeSyncClient()
    store.mark_synced(TODAY)
    sync.poll(store, client, days=1, today=TODAY)
    assert client.fetched == [TODAY]
    sync.poll(store, client, force=True, days=1, today=TODAY)
    assert client.fetched == [TODAY, TODAY]


@pytest.mark.parametrize(
    ("age_days", "elapsed", "expected_fetch"),
    [
        (0, datetime.timedelta(minutes=59), False),
        (0, datetime.timedelta(minutes=60), True),
        (1, datetime.timedelta(minutes=119), False),
        (1, datetime.timedelta(hours=2), True),
        (2, datetime.timedelta(minutes=119), False),
        (2, datetime.timedelta(hours=2), True),
        (3, datetime.timedelta(hours=23, minutes=59), False),
        (3, datetime.timedelta(hours=24), True),
        (7, datetime.timedelta(hours=23, minutes=59), False),
        (7, datetime.timedelta(hours=24), True),
        (8, datetime.timedelta(days=365), False),
    ],
)
def test_poll_uses_adaptive_ttl_boundaries(store, age_days, elapsed, expected_fetch):
    day = TODAY - datetime.timedelta(days=age_days)
    mark_complete(store, day, NOW - elapsed)
    client = FakeSyncClient()

    sync.poll(store, client, start=day, end=day, today=TODAY, now=NOW)

    assert client.fetched == ([day] if expected_fetch else [])


def test_zero_ttl_always_refreshes(store, monkeypatch):
    monkeypatch.setenv("MFP_CACHE_TODAY_TTL_MINUTES", "0")
    mark_complete(store, TODAY, NOW)
    client = FakeSyncClient()

    sync.poll(store, client, start=TODAY, end=TODAY, today=TODAY, now=NOW)

    assert client.fetched == [TODAY]


def test_custom_policy_changes_age_buckets(store, monkeypatch):
    monkeypatch.setenv("MFP_CACHE_RECENT_DAYS", "3")
    monkeypatch.setenv("MFP_CACHE_RECENT_TTL_HOURS", "4")
    monkeypatch.setenv("MFP_CACHE_AUTO_REFRESH_DAYS", "5")
    monkeypatch.setenv("MFP_CACHE_HISTORICAL_TTL_HOURS", "8")
    recent_day = TODAY - datetime.timedelta(days=3)
    historical_day = TODAY - datetime.timedelta(days=4)
    fresh_historical_day = TODAY - datetime.timedelta(days=5)
    archived_day = TODAY - datetime.timedelta(days=6)
    mark_complete(store, recent_day, NOW - datetime.timedelta(hours=5))
    mark_complete(store, historical_day, NOW - datetime.timedelta(hours=9))
    mark_complete(store, fresh_historical_day, NOW - datetime.timedelta(hours=5))
    mark_complete(store, archived_day, NOW - datetime.timedelta(days=365))
    client = FakeSyncClient()

    sync.poll(
        store,
        client,
        start=archived_day,
        end=recent_day,
        today=TODAY,
        now=NOW,
    )

    assert client.fetched == [historical_day, recent_day]


def test_complete_archived_day_is_indefinite_but_incomplete_day_fetches(store):
    day = TODAY - datetime.timedelta(days=8)
    mark_complete(store, day, NOW - datetime.timedelta(days=365))
    store.mark_component(day.isoformat(), "note", complete=False, fetched_at=NOW)
    client = FakeSyncClient()

    sync.poll(store, client, start=day, end=day, today=TODAY, now=NOW)
    assert client.fetched == [day]

    client.fetched.clear()
    sync.poll(store, client, start=day, end=day, today=TODAY, now=NOW)
    assert client.fetched == []


def test_missing_archived_day_fetches_once(store):
    day = TODAY - datetime.timedelta(days=8)
    client = FakeSyncClient()

    sync.poll(store, client, start=day, end=day, today=TODAY, now=NOW)
    assert client.fetched == [day]

    client.fetched.clear()
    sync.poll(store, client, start=day, end=day, today=TODAY, now=NOW)
    assert client.fetched == []


def test_force_refresh_bypasses_indefinite_archive_cache(store):
    day = TODAY - datetime.timedelta(days=8)
    mark_complete(store, day, NOW - datetime.timedelta(days=365))
    client = FakeSyncClient()

    sync.poll(
        store,
        client,
        start=day,
        end=day,
        today=TODAY,
        now=NOW,
        force=True,
    )

    assert client.fetched == [day]


def test_poll_mixed_range_fetches_only_due_diary_days(store):
    start = TODAY - datetime.timedelta(days=8)
    for age_days in range(9):
        day = TODAY - datetime.timedelta(days=age_days)
        if age_days == 7:
            elapsed = datetime.timedelta(hours=24)
        elif age_days >= 3:
            elapsed = datetime.timedelta(hours=23)
        elif age_days >= 1:
            elapsed = datetime.timedelta(hours=1)
        else:
            elapsed = datetime.timedelta(minutes=30)
        mark_complete(store, day, NOW - elapsed)
    client = FakeSyncClient()

    sync.poll(store, client, start=start, end=TODAY, today=TODAY, now=NOW)

    assert client.fetched == [TODAY - datetime.timedelta(days=7)]


def test_stale_note_refreshes_the_coupled_day(store):
    day = TODAY - datetime.timedelta(days=1)
    mark_complete(store, day, NOW - datetime.timedelta(hours=1))
    store.mark_component(
        day.isoformat(),
        "note",
        complete=True,
        fetched_at=NOW - datetime.timedelta(hours=2),
    )
    client = FakeSyncClient()

    sync.poll(store, client, start=day, end=day, today=TODAY, now=NOW)

    assert client.fetched == [day]


def test_stale_measurements_refresh_without_refetching_diary(store):
    day = TODAY - datetime.timedelta(days=1)
    mark_complete(store, day, NOW - datetime.timedelta(hours=1))
    store.mark_component(
        day.isoformat(),
        "measurements",
        complete=True,
        fetched_at=NOW - datetime.timedelta(hours=2),
    )
    client = FakeSyncClient()

    sync.poll(store, client, start=day, end=day, today=TODAY, now=NOW)

    assert client.fetched == []
    assert client.measurements_earliest == day


def test_poll_records_weights(store):
    client = FakeSyncClient()
    client.weights = {TODAY: 80.0, TODAY - datetime.timedelta(days=400): 90.0}
    sync.poll(store, client, days=3, force=True, today=TODAY)
    assert store.nutrition(TODAY.isoformat())["weight"] == 80.0


def test_poll_backfills_weight_for_already_cached_day(store):
    """A weigh-in can land on a day whose nutrition is already cached."""
    window_start = TODAY - datetime.timedelta(days=2)
    yesterday = TODAY - datetime.timedelta(days=1)
    for day in (window_start, yesterday):
        store.upsert_nutrition(day.isoformat(), calories=2000.0)
        store.mark_component(day.isoformat(), "nutrition_diary", complete=True)
        store.mark_component(day.isoformat(), "note", complete=True)

    client = FakeSyncClient()
    client.weights = {yesterday: 79.5}
    sync.poll(store, client, days=3, today=TODAY)

    assert client.fetched == [TODAY]
    assert client.measurements_earliest == window_start
    assert store.nutrition(yesterday.isoformat())["weight"] == 79.5


def test_poll_propagates_auth_errors(store):
    class ExpiredClient(FakeSyncClient):
        def get_date(self, day):
            raise MyfitnesspalLoginError("session expired")

    with pytest.raises(MyfitnesspalLoginError):
        sync.poll(store, ExpiredClient(), days=2, force=True)


def test_poll_skips_bad_days_without_auth_errors(store):
    class FlakyClient(FakeSyncClient):
        def get_date(self, day):
            self.fetched.append(day)
            if len(self.fetched) == 1:
                raise ValueError("parse error")
            return FakeDay()

    client = FlakyClient()
    sync.poll(store, client, days=2, force=True)
    assert len(client.fetched) == 2


def test_poll_range_is_inclusive_and_weight_only_day_is_refetched(store):
    start = TODAY - datetime.timedelta(days=2)
    store.upsert_nutrition(start.isoformat(), weight=79.0)
    client = FakeSyncClient()
    sync.poll(store, client, start=start, end=TODAY, today=TODAY)
    assert client.fetched == [start, start + datetime.timedelta(days=1), TODAY]


def test_incomplete_day_retries_but_fresh_complete_historical_day_skips(store):
    yesterday = TODAY - datetime.timedelta(days=1)
    store.mark_component(yesterday.isoformat(), "nutrition_diary", complete=False)
    client = FakeSyncClient()
    sync.poll(store, client, start=yesterday, end=yesterday, today=TODAY)
    assert client.fetched == [yesterday]
    client.fetched.clear()
    sync.poll(store, client, start=yesterday, end=yesterday, today=TODAY)
    assert client.fetched == []


def test_refresh_failure_preserves_cached_day_and_returns_warning(store):
    yesterday = TODAY - datetime.timedelta(days=1)
    store.upsert_nutrition(yesterday.isoformat(), calories=123)
    store.replace_diary(yesterday.isoformat(), [{"name": "Old"}])

    class BrokenClient(FakeSyncClient):
        def get_date(self, day):
            raise ValueError("bad parse")

    warnings = sync.poll(
        store, BrokenClient(), start=yesterday, end=yesterday, today=TODAY
    )
    assert warnings and "sync for" in warnings[0]
    assert store.nutrition(yesterday.isoformat())["calories"] == 123
    assert store.diary(yesterday.isoformat())[0]["name"] == "Old"
    assert store.component_status(yesterday.isoformat(), "nutrition_diary")["complete"] is False


def test_note_failure_is_incomplete_and_retried(store):
    yesterday = TODAY - datetime.timedelta(days=1)

    class BrokenNoteSession(FakeNoteSession):
        def get(self, url, **kwargs):
            raise ValueError("note unavailable")

    client = FakeSyncClient()
    client.session = BrokenNoteSession(None)
    warnings = sync.poll(store, client, start=yesterday, end=yesterday, today=TODAY)
    assert any("note fetch" in warning for warning in warnings)
    assert store.component_status(yesterday.isoformat(), "nutrition_diary")["complete"] is True
    assert store.component_status(yesterday.isoformat(), "note")["complete"] is False

    client.session = FakeNoteSession("recovered")
    client.fetched.clear()
    sync.poll(store, client, start=yesterday, end=yesterday, today=TODAY)
    assert client.fetched == [yesterday]
    assert store.note(yesterday.isoformat()) == "recovered"
