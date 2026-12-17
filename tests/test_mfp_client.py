import hashlib
import json
from datetime import date
from pathlib import Path

import pytest
from lxml import html

from myfitnesspal_mcp import mfp_client


def test_missing_session_gives_mode_appropriate_reconnect_hint(monkeypatch):
    monkeypatch.setattr(mfp_client.auth, "load_cookies", lambda: None)

    with pytest.raises(mfp_client.NotConnectedError) as caught:
        mfp_client.get_client()

    message = str(caught.value)
    assert message == mfp_client.RECONNECT_HINT
    assert "Connect / reconnect page" in message
    assert "uvx mfp-mcp auth" in message
    assert "myfitnesspal-mcp auth" not in message


def test_diary_route_preserves_identity_and_checks_principal(tmp_path, monkeypatch):
    import hashlib
    import json
    from datetime import date
    import pytest
    client = object.__new__(mfp_client.CurlCffiClient)
    client._user_metadata = {"username": "synthetic@example.invalid"}
    client._auth_data = {"user_id": "synthetic-principal"}
    monkeypatch.setattr(mfp_client.config, "account_data_dir", lambda username: tmp_path)
    hint = {"username": "synthetic-user", "principal_sha256": hashlib.sha256(b"synthetic-principal").hexdigest()}
    path = tmp_path / "diary-username.json"
    path.write_text(json.dumps(hint))
    url = client._get_url_for_date(date(2026, 9, 20), client.effective_username)
    assert url.endswith('/food/diary/synthetic-user?date=2026-09-20')
    assert client.effective_username == "synthetic@example.invalid"
    assert '/friend?' in client._get_url_for_date(date(2026, 9, 20), client.effective_username, 'friend')
    hint['principal_sha256'] = 'wrong'
    path.write_text(json.dumps(hint))
    with pytest.raises(mfp_client.ClientInitializationError):
        client._get_url_for_date(date(2026, 9, 20), client.effective_username)


def test_cookies_to_jar_scopes_to_myfitnesspal():
    jar = mfp_client.cookies_to_jar({"a": "1", "b": "2"})
    cookies = list(jar)
    assert {c.name for c in cookies} == {"a", "b"}
    assert all(c.domain == ".myfitnesspal.com" and c.secure for c in cookies)


def test_username_override_used_when_profile_fails(monkeypatch):
    captured = {}

    class FakeClient:
        def __init__(self, jar, username=None, impersonate=None):
            self._username_override = username
            captured["impersonate"] = impersonate

        def _get_user_metadata(self):
            return mfp_client.CurlCffiClient._get_user_metadata(self)

        def _get_auth_data(self):
            return {}

    def boom(self):
        raise RuntimeError("status 500")

    monkeypatch.setattr(mfp_client.myfitnesspal.Client, "_get_user_metadata", boom)

    fake = FakeClient(None, username="injected-name", impersonate="chrome124")
    assert fake._get_user_metadata() == {"username": "injected-name"}
    assert captured["impersonate"] == "chrome124"


def test_is_auth_error_uses_typed_or_structured_signals():
    assert mfp_client.is_auth_error(mfp_client.AuthenticationError("expired"))
    exc = RuntimeError("request failed")
    exc.status_code = 401
    assert mfp_client.is_auth_error(exc)
    assert not mfp_client.is_auth_error(RuntimeError("401 Unauthorized"))
    assert not mfp_client.is_auth_error(RuntimeError("no food found"))


def test_reset_closes_cached_session(monkeypatch):
    closed = []
    fake = type("Client", (), {"session": type("Session", (), {"close": lambda self: closed.append(True)})()})()
    monkeypatch.setattr(mfp_client, "_client", fake)
    mfp_client.reset()
    assert closed == [True]
    assert mfp_client._client is None


@pytest.fixture
def empty_diary_client(tmp_path, monkeypatch):
    client = object.__new__(mfp_client.CurlCffiClient)
    client._user_metadata = {"username": "synthetic@example.invalid"}
    client._auth_data = {"user_id": "synthetic-principal"}
    client.unit_aware = False
    monkeypatch.setattr(mfp_client.config, "account_data_dir", lambda username: tmp_path)
    (tmp_path / "diary-username.json").write_text(json.dumps({
        "username": "synthetic-user",
        "principal_sha256": hashlib.sha256(b"synthetic-principal").hexdigest(),
    }))
    document = html.document_fromstring((Path(__file__).parent / "fixtures/empty-diary.html").read_text())
    calls = []

    def fetch(url):
        calls.append(url)
        return document

    monkeypatch.setattr(client, "_get_document_for_url", fetch)
    return client, document, calls


@pytest.mark.parametrize("date_args", [(date(2026, 12, 17),), (2026, 12, 17)])
def test_empty_diary_uses_explicit_zero_totals(empty_diary_client, date_args):
    client, _, calls = empty_diary_client
    day = client.get_date(*date_args)
    assert list(day.entries) == []
    assert day.totals == dict.fromkeys(("calories", "carbohydrates", "fat", "protein", "sodium", "sugar"), 0.0)
    assert day.goals["calories"] == 2100
    assert len(calls) == 1
    assert calls[0].endswith("/food/diary/synthetic-user?date=2026-12-17")


@pytest.mark.parametrize("invalid", ["N/A", "—", "", "1", "0?", "NaN"])
def test_empty_diary_does_not_infer_zero_from_invalid_totals(empty_diary_client, invalid):
    client, document, _ = empty_diary_client
    cell = document.xpath("//tr[@class='total']/td[3]/span[@class='macro-value']")[0]
    cell.text = invalid
    assert client.get_date(date(2026, 12, 17)).totals == {}


def test_empty_diary_requires_actual_numeric_goal_row(empty_diary_client):
    client, document, _ = empty_diary_client
    goal = document.xpath("//tr[@class='total alt']/td[2]")[0]
    goal.text = "N/A"
    assert client.get_date(date(2026, 12, 17)).totals == {}
    goal.text = "2,100"
    document.xpath("//tr[@class='total alt']/td[1]")[0].text = "Remaining"
    assert client.get_date(date(2026, 12, 17)).totals == {}


def test_empty_diary_requires_unambiguous_total_row(empty_diary_client):
    client, document, _ = empty_diary_client
    row = document.xpath("//tr[@class='total']")[0]
    row.addnext(html.fromstring(html.tostring(row)))
    assert client.get_date(date(2026, 12, 17)).totals == {}


def test_empty_diary_requires_a_total_for_each_required_nutrient(empty_diary_client):
    client, document, _ = empty_diary_client
    row = document.xpath("//tr[@class='total']")[0]
    row.remove(row.findall("td")[4])
    assert client.get_date(date(2026, 12, 17)).totals == {}


def test_empty_diary_maps_reordered_nutrient_headers(empty_diary_client):
    client, document, _ = empty_diary_client
    for row in document.xpath("//tr[@class='meal_header' or @class='total' or @class='total alt']"):
        cells = row.findall("td")
        row.remove(cells[4])
        row.insert(1, cells[4])
    day = client.get_date(date(2026, 12, 17))
    assert day.totals["protein"] == 0
    assert day.goals["protein"] == 120
    assert day.goals["calories"] == 2100


def test_empty_diary_with_unparsed_food_entry_is_not_zero(empty_diary_client):
    client, document, _ = empty_diary_client
    row = html.fragment_fromstring('<tr class="changed-layout"><td><a data-food-entry-id="synthetic">Entry</a></td></tr>')
    document.xpath("//tr[@class='meal_header']")[0].addnext(row)
    assert client.get_date(date(2026, 12, 17)).totals == {}


def test_populated_diary_still_uses_entry_totals(empty_diary_client):
    client, document, _ = empty_diary_client
    entry = html.fragment_fromstring('<tr><td><a data-food-entry-id="synthetic">Synthetic food</a></td><td>50</td><td>1</td><td>2</td><td>3</td><td>4</td><td>5</td></tr>')
    document.xpath("//tr[@class='meal_header']")[0].addnext(entry)
    day = client.get_date(date(2026, 12, 17))
    assert len(list(day.entries)) == 1
    assert day.totals["calories"] == 50


def test_empty_friend_diary_unchanged(empty_diary_client):
    client, _, _ = empty_diary_client
    assert client.get_date(date(2026, 12, 17), friend_username="friend").totals == {}


def test_empty_diary_persists_only_verified_zero_totals(empty_diary_client, store, monkeypatch):
    from myfitnesspal_mcp import diary
    from myfitnesspal_mcp.acquisition import MyFitnessPalAcquirer
    from myfitnesspal_mcp.service import NutritionService

    client, document, _ = empty_diary_client
    monkeypatch.setattr(diary, "get_note", lambda *_: "")
    monkeypatch.setattr(client, "_get_water", lambda *_: 0)
    selected = date(2026, 12, 17)
    service = NutritionService(store, acquirer=MyFitnessPalAcquirer(client_factory=lambda: client), retry_attempts=1)
    result = service.sync_day(selected, force=True)
    assert result.source == "upstream" and result.refreshed
    record = store.nutrition(selected.isoformat())
    assert all(record["nutrients"][key] == 0 for key in ("calories", "carbohydrates", "fat", "protein"))
    assert store.diary(selected.isoformat()) == []
    assert store.component_status(selected.isoformat(), "nutrition_diary")["complete"]

    document.xpath("//tr[@class='total']/td[2]")[0].text = "Missing"
    failed = service.sync_day(selected, force=True)
    assert failed.source == "stale_cache" and not failed.refreshed
    assert store.nutrition(selected.isoformat()) == record
