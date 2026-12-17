import asyncio
import hashlib
import json
import subprocess
import sys
import time
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from myfitnesspal_mcp import auth, browser_client, config, mfp_client, session_persistence
from myfitnesspal_mcp.onboarding import AccountMismatch, Onboarding
from myfitnesspal_mcp.store import Store


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.delenv("MFP_COOKIE", raising=False)
    monkeypatch.delenv("MFP_USERNAME", raising=False)
    monkeypatch.delenv("MFP_DATABASE_PATH", raising=False)
    monkeypatch.setenv("MFP_MCP_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(config, "cookies_path", lambda: tmp_path / "credentials.json")
    monkeypatch.setattr(config, "_restrict_owned_directory", lambda p: None)
    monkeypatch.setattr(auth, "_restrict_windows", lambda p: None)
    result = Onboarding()
    yield result
    result.executor.shutdown(wait=True)
    mfp_client.reset()


def fake_validation(monkeypatch, username="tester"):
    client = SimpleNamespace(
        effective_username=username,
        user_id="id-" + username,
        session=SimpleNamespace(
            cookies=SimpleNamespace(jar=mfp_client.cookies_to_jar({})),
            close=lambda: None,
        ),
    )
    monkeypatch.setattr(mfp_client, "build_client", lambda *a, **kw: client)
    return client


def test_reject_environment_cookie(monkeypatch):
    monkeypatch.setenv("MFP_COOKIE", "synthetic")
    with pytest.raises(ValueError, match="Unset"):
        Onboarding()


def test_activity_is_bounded_and_rejection_explained(manager):
    assert not manager.queue_day(date.today())
    assert "no saved session" in manager.status()["activity"][-1]["message"]
    for _ in range(110):
        manager.report("Synthetic progress")
    assert len(manager.status()["activity"]) == 100


def test_manual_refresh_forwards_force(manager):
    auth.save_cookies({auth.SESSION_COOKIE: "synthetic"}, "tester")
    assert manager.queue_day(date.today(), force=True)
    name, fn, args = manager.queue.get_nowait()
    assert args == (date.today(), True)


def test_paste_closes_old_browser(manager, monkeypatch):
    fake_validation(monkeypatch)
    calls = []
    monkeypatch.setattr(browser_client, "call", lambda operation, **kw: calls.append(operation))
    manager.browser_session = "synthetic-lease"
    manager.finish(cookies={auth.SESSION_COOKIE: "synthetic"})
    assert manager.browser_session is None
    assert calls == ["cancel"]


def test_missing_nutrition_is_not_success(manager, monkeypatch):
    from myfitnesspal_mcp import onboarding
    observed = {}
    def sync(*args, **kwargs):
        observed.update(kwargs)
        return [SimpleNamespace(source="upstream", warnings=[])]
    service = SimpleNamespace(sync_range=sync, store=SimpleNamespace(
        nutrition=lambda day: {"nutrients": {}, "goals": {}}, close=lambda: None))
    monkeypatch.setattr(onboarding, "create_service", lambda **kw: service)
    with pytest.raises(onboarding.IncompleteSync):
        manager._sync(date.today(), force=True)
    assert observed == {"force": True}


def test_bad_login_preserves_credentials(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "old"}, "tester")
    monkeypatch.setattr(mfp_client, "build_client", lambda *a, **kw: (_ for _ in ()).throw(
        mfp_client.AuthenticationError("synthetic failure")))
    with pytest.raises(mfp_client.AuthenticationError):
        manager.finish(cookies={auth.SESSION_COOKIE: "new"})
    assert auth.load_cookies()[auth.SESSION_COOKIE] == "old"


def test_wrong_account_preserves_credentials(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "old"}, "tester")
    fake_validation(monkeypatch, "other")
    with pytest.raises(AccountMismatch):
        manager.finish(cookies={auth.SESSION_COOKIE: "new"})
    assert auth.saved_username() == "tester"
    assert auth.load_cookies()[auth.SESSION_COOKIE] == "old"


def test_repair_diary_username_preserves_account_and_credentials(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "synthetic"}, "tester")
    directory = config.account_data_dir("tester")
    fingerprint = hashlib.sha256(b"id-tester").hexdigest()
    (directory / "principal.sha256").write_text(fingerprint + "\n")
    with StoreContext("tester"):
        pass
    fake_validation(monkeypatch)
    manager.repair_diary_username("verified-name")
    assert json.loads((directory / "diary-username.json").read_text()) == {
        "username": "verified-name", "principal_sha256": fingerprint,
    }
    assert auth.saved_username() == "tester"
    assert auth.load_cookies()[auth.SESSION_COOKIE] == "synthetic"
    with StoreContext("tester"):
        pass


@pytest.mark.parametrize("username", ["person@example.com", "../other", "", " space", "bad\nname"])
def test_repair_diary_username_rejects_invalid_input(manager, username):
    with pytest.raises(ValueError):
        manager.repair_diary_username(username)


def test_repair_diary_username_fails_closed_on_principal_mismatch(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "synthetic"}, "tester")
    directory = config.account_data_dir("tester")
    (directory / "principal.sha256").write_text(hashlib.sha256(b"different").hexdigest())
    fake_validation(monkeypatch)
    with pytest.raises(AccountMismatch):
        manager.repair_diary_username("verified-name")
    assert not (directory / "diary-username.json").exists()
    assert auth.saved_username() == "tester"


def test_repair_diary_username_requires_saved_session(manager, monkeypatch):
    fake_validation(monkeypatch)
    with pytest.raises(mfp_client.NotConnectedError):
        manager.repair_diary_username("verified-name")
    assert not list(config.data_dir().rglob("diary-username.json"))


def test_repair_diary_username_rejects_expired_session_without_overwriting_hint(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "expired-synthetic"}, "tester")
    directory = config.account_data_dir("tester")
    hint = directory / "diary-username.json"
    hint.write_text("previous hint\n")
    monkeypatch.setattr(mfp_client, "build_client", lambda *a, **kw: (_ for _ in ()).throw(
        mfp_client.AuthenticationError("expired synthetic session")))
    with pytest.raises(mfp_client.AuthenticationError):
        manager.repair_diary_username("verified-name")
    assert hint.read_text() == "previous hint\n"


def test_repair_diary_username_requires_existing_bound_archive(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "synthetic"}, "tester")
    directory = config.account_data_dir("tester")
    (directory / "principal.sha256").write_text(hashlib.sha256(b"id-tester").hexdigest())
    fake_validation(monkeypatch)
    database = config.database_path("tester")
    assert not database.exists()
    with pytest.raises(AccountMismatch):
        manager.repair_diary_username("verified-name")
    assert not database.exists()
    assert not (directory / "diary-username.json").exists()


def test_repair_diary_username_rejects_different_archive_binding(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "synthetic"}, "tester")
    directory = config.account_data_dir("tester")
    (directory / "principal.sha256").write_text(hashlib.sha256(b"id-tester").hexdigest())
    fake_validation(monkeypatch)
    store = Store(config.database_path("tester"), account_id=config.account_key("other"))
    store.close()
    with pytest.raises(AccountMismatch):
        manager.repair_diary_username("verified-name")
    assert not (directory / "diary-username.json").exists()


def test_finish_validates_then_promotes(manager, monkeypatch):
    fake_validation(monkeypatch)
    calls = []
    def browser(operation, **kwargs):
        calls.append(operation)
        if operation == "harvest":
            return {"cookies": {auth.SESSION_COOKIE: "synthetic"}}
        assert auth.load_cookies()[auth.SESSION_COOKIE] == "synthetic"
        return {"ok": True}
    monkeypatch.setattr(browser_client, "call", browser)
    manager.browser_session = "lease"
    manager.finish()
    assert calls == ["harvest", "commit"]
    assert manager.browser_session is None


def test_disconnect_retains_archive_and_allows_new_account(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "old"}, "tester")
    with StoreContext("tester") as store:
        store.upsert_nutrition(date.today().isoformat(), calories=100)
    monkeypatch.setattr(browser_client, "call", lambda *a, **kw: {})
    manager.disconnect()
    assert not auth.load_cookies()
    assert manager.archived_day(date.today())["data"]["nutrition"]["calories"] == 100
    fake_validation(monkeypatch, "other")
    manager.finish(cookies={auth.SESSION_COOKIE: "new"})
    assert auth.saved_username() == "other"
    with StoreContext("tester") as store:
        assert store.nutrition(date.today().isoformat())["calories"] == 100


class StoreContext:
    def __init__(self, username):
        self.store = Store(config.database_path(username), account_id=config.account_key(username))
    def __enter__(self):
        return self.store
    def __exit__(self, *args):
        self.store.close()


def test_cached_read_does_not_contact_upstream(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "old"}, "tester")
    monkeypatch.setattr(mfp_client, "get_client", lambda: pytest.fail("upstream accessed"))
    with StoreContext("tester") as store:
        store.upsert_nutrition(date.today().isoformat(), calories=100)
        store.mark_component(date.today().isoformat(), "nutrition_diary", complete=True,
                             fetched_at=datetime.now(timezone.utc))
    result = manager.archived_day(date.today())
    assert result["status"] == "cached"
    assert result["retrieved_at"]


def test_archive_month_uses_only_saved_account_and_survives_disconnect(manager, monkeypatch):
    start, end = date(2024, 2, 1), date(2024, 2, 29)
    with StoreContext("tester") as store:
        store.upsert_nutrition("2024-02-29", calories=0, protein=0, carbs=0, fat=0)
        store.upsert_nutrition("2024-02-01", calories=100)
        store.upsert_nutrition("2024-02-10", weight=150)
        store.upsert_nutrition("2024-03-01", calories=123)
        store.set_note("2024-02-11", "synthetic note only")
        store.record_sync_failure("2024-02-12", "synthetic failure")
    with StoreContext("other") as store:
        store.upsert_nutrition("2024-02-15", calories=200)
    monkeypatch.setattr(mfp_client, "get_client", lambda: pytest.fail("upstream accessed"))
    assert manager.archive_month(start, end) == []

    auth.save_cookies({auth.SESSION_COOKIE: "synthetic"}, "tester")
    assert manager.archive_month(start, end) == ["2024-02-01", "2024-02-29"]
    monkeypatch.setattr(browser_client, "call", lambda *args, **kwargs: {})
    manager.disconnect()
    assert not auth.load_cookies()
    assert manager.archive_month(start, end) == ["2024-02-01", "2024-02-29"]
    assert not manager.pending


def test_archive_month_rejects_mismatched_account_binding(manager):
    auth.save_cookies({auth.SESSION_COOKIE: "synthetic"}, "tester")
    path = config.database_path("tester")
    store = Store(path, account_id=config.account_key("other"))
    store.upsert_nutrition("2024-02-01", calories=200)
    store.close()
    with pytest.raises(ValueError, match="different account"):
        manager.archive_month(date(2024, 2, 1), date(2024, 2, 29))


def test_archive_month_does_not_create_a_missing_database(manager):
    auth.save_cookies({auth.SESSION_COOKIE: "synthetic"}, "tester")
    path = config.database_path("tester")
    assert manager.archive_month(date(2024, 2, 1), date(2024, 2, 29)) == []
    assert not path.exists()


def test_queue_deduplicates_and_serializes(manager):
    async def check():
        observed = []
        assert manager.enqueue("one", observed.append, 1)
        assert manager.enqueue("one", observed.append, 2)
        assert manager.enqueue("two", observed.append, 3)
        worker = asyncio.create_task(manager.worker())
        await manager.queue.join()
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        assert observed == [1, 3]
    asyncio.run(check())


def test_worker_redacts_exception_text(manager):
    def fail():
        raise RuntimeError("secret-cookie-do-not-disclose")
    async def check():
        manager.enqueue("test", fail)
        worker = asyncio.create_task(manager.worker())
        await manager.queue.join()
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        assert "secret-cookie" not in str(manager.status())
    asyncio.run(check())


def test_sync_is_not_queued_during_interactive_login(manager):
    auth.save_cookies({auth.SESSION_COOKIE: "old"}, "tester")
    manager.browser_session = "lease"
    manager.browser_deadline = time.monotonic() + 60
    assert manager.queue_day(date.today()) is False
    assert not manager.pending


def test_same_username_different_principal_is_rejected(manager, monkeypatch):
    fake_validation(monkeypatch)
    manager.finish(cookies={auth.SESSION_COOKIE: "old"})
    other = SimpleNamespace(effective_username="tester", user_id="different-principal",
                            session=SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(mfp_client, "build_client", lambda *a, **kw: other)
    with pytest.raises(AccountMismatch):
        manager.finish(cookies={auth.SESSION_COOKIE: "new"})
    assert auth.load_cookies()[auth.SESSION_COOKIE] == "old"


def test_failed_refresh_marks_reconnect_required(manager, monkeypatch):
    auth.save_cookies({auth.SESSION_COOKIE: "old"}, "tester")
    def fail_client():
        raise mfp_client.AuthenticationError("expired")
    def fail_browser(*args, **kwargs):
        raise RuntimeError("browser unavailable")
    monkeypatch.setattr(mfp_client, "get_client", fail_client)
    monkeypatch.setattr(browser_client, "call", fail_browser)
    async def check():
        manager.queue_day(date.today())
        worker = asyncio.create_task(manager.worker())
        await manager.queue.join()
        worker.cancel()
        await asyncio.gather(worker, return_exceptions=True)
        assert manager.reconnect
        assert not manager.queue_day(date.today())
    asyncio.run(check())


def test_import_saves_token_reissued_during_account_validation(manager, monkeypatch):
    client = fake_validation(monkeypatch)
    reissued = next(iter(mfp_client.cookies_to_jar({auth.SESSION_COOKIE: "reissued"})))
    reissued.expires = int(time.time()) + 3600
    client.session.cookies.jar.set_cookie(reissued)

    manager.finish(cookies={auth.SESSION_COOKIE: "imported"})

    assert auth.load_cookies() == {auth.SESSION_COOKIE: "reissued"}
    assert auth.saved_username() == "tester"


def test_web_sync_renews_once_and_reloads_saved_rotation(manager, monkeypatch):
    client = fake_validation(monkeypatch)
    manager.finish(cookies={auth.SESSION_COOKIE: "old"})
    builds, attempts, synced = [], [], []

    def build(cookies, username=None):
        builds.append(cookies)
        return client

    def renew(session, previous):
        attempts.append(previous)
        return {auth.SESSION_COOKIE: "renewed"}

    monkeypatch.setattr(mfp_client, "build_client", build)
    monkeypatch.setattr(session_persistence, "renew_cookies", renew)
    monkeypatch.setattr(manager, "_sync", lambda day, force=False: synced.append(day))
    manager.sync_day(date.today())
    manager.sync_day(date.today())
    assert attempts == [{auth.SESSION_COOKIE: "old"}]
    assert len(synced) == 2
    assert manager.status()["session_renewal"]["status"] == "renewed"

    mfp_client.reset()
    assert mfp_client.get_client() is client
    assert builds[-1] == {auth.SESSION_COOKIE: "renewed"}
    assert auth.saved_username() == "tester"
    # A fresh interpreter sees the renewed credential without a cached client.
    subprocess.run(
        [
            sys.executable, "-c",
            "from pathlib import Path; import sys; from myfitnesspal_mcp import auth, config; "
            "config.cookies_path = lambda: Path(sys.argv[1]); "
            "assert auth.load_cookies() == {auth.SESSION_COOKIE: 'renewed'}",
            str(config.cookies_path()),
        ],
        check=True, capture_output=True,
    )


@pytest.mark.parametrize("change", ["newer import", "disconnect"])
def test_stale_renewal_cannot_replace_changed_credentials(manager, monkeypatch, change):
    fake_validation(monkeypatch)
    manager.finish(cookies={auth.SESSION_COOKIE: "old"})
    monkeypatch.setattr(browser_client, "call", lambda *a, **kw: None)

    def renew(session, previous):
        if change == "disconnect":
            manager.disconnect()
        else:
            manager.finish(cookies={auth.SESSION_COOKIE: "newer"})
        return {auth.SESSION_COOKIE: "late"}

    monkeypatch.setattr(session_persistence, "renew_cookies", renew)
    manager._check_saved_session()
    assert auth.load_cookies() == (None if change == "disconnect" else {auth.SESSION_COOKIE: "newer"})
    assert manager.status()["session_renewal"] is None


def test_unconfirmed_renewal_keeps_credentials_and_syncs(manager, monkeypatch):
    fake_validation(monkeypatch)
    manager.finish(cookies={auth.SESSION_COOKIE: "old"})
    monkeypatch.setattr(session_persistence, "renew_cookies", lambda *args: None)
    synced = []
    monkeypatch.setattr(manager, "_sync", lambda day, force=False: synced.append(day))

    manager.sync_day(date.today())

    assert synced == [date.today()]
    assert auth.load_cookies() == {auth.SESSION_COOKIE: "old"}
    assert manager.status()["session_renewal"]["status"] == "unconfirmed"
    assert not manager.reconnect


def test_saved_principal_mismatch_is_rejected_before_renewal(manager, monkeypatch):
    client = fake_validation(monkeypatch)
    manager.finish(cookies={auth.SESSION_COOKIE: "old"})
    client.user_id = "different-principal"
    monkeypatch.setattr(session_persistence, "renew_cookies", lambda *args: pytest.fail("unexpected renewal"))

    with pytest.raises(AccountMismatch):
        manager._check_saved_session()
    assert auth.load_cookies() == {auth.SESSION_COOKIE: "old"}


def test_historical_sync_skips_complete_cache_and_forces_requested_dates(manager, monkeypatch, tmp_path):
    from myfitnesspal_mcp import onboarding
    auth.save_cookies({auth.SESSION_COOKIE: "old"}, "tester")
    monkeypatch.setattr(mfp_client, "get_client", lambda: object())
    start, end = date(2026, 1, 1), date(2026, 1, 2)
    calls = []

    class Acquirer:
        def fetch_weights(self, first, last):
            return {}

    class Service:
        def __init__(self):
            self.store = Store(tmp_path / "historical.db")
            self.acquirer = Acquirer()
            self.propagate_auth_errors = False
            self.store.mark_component(start.isoformat(), "nutrition_diary", complete=True,
                                      fetched_at=datetime.now(timezone.utc))
        def sync_day(self, selected, force=False):
            calls.append((selected, force))
            self.store.mark_component(selected.isoformat(), "nutrition_diary", complete=True,
                                      fetched_at=datetime.now(timezone.utc))
            return SimpleNamespace(source="upstream", refreshed=True)

    service = Service()
    monkeypatch.setattr(onboarding, "create_service", lambda **kwargs: service)
    manager.job = {"state": "queued", "total": 2, "refreshed": 0, "skipped": 0, "failed": 0}
    manager.sync_historical(start, end, False)
    assert calls == [(end, True)]
    assert manager.status()["job"]["skipped"] == 1
    assert manager.status()["job"]["refreshed"] == 1
    assert manager.status()["job"]["state"] == "completed"


def test_historical_force_refreshes_all_dates(manager, monkeypatch, tmp_path):
    from myfitnesspal_mcp import onboarding
    auth.save_cookies({auth.SESSION_COOKIE: "old"}, "tester")
    monkeypatch.setattr(mfp_client, "get_client", lambda: object())
    selected = date(2026, 1, 1)
    calls = []
    store = Store(tmp_path / "forced.db")
    store.mark_component(selected.isoformat(), "nutrition_diary", complete=True,
                         fetched_at=datetime.now(timezone.utc))
    service = SimpleNamespace(
        store=store, propagate_auth_errors=False,
        acquirer=SimpleNamespace(fetch_weights=lambda first, last: {}),
        sync_day=lambda day, force=False: (
            calls.append((day, force)) or SimpleNamespace(source="upstream", refreshed=True)
        ),
    )
    monkeypatch.setattr(onboarding, "create_service", lambda **kwargs: service)
    manager.job = {"state": "queued", "total": 1, "refreshed": 0, "skipped": 0, "failed": 0}
    manager.sync_historical(selected, selected, True)
    assert calls == [(selected, True)]
    assert manager.status()["job"]["refreshed"] == 1


def test_historical_cancel_and_archive_view_are_safe(manager):
    selected = date.today()
    manager.job = {"state": "running", "total": 10, "processed": 0,
                   "refreshed": 0, "skipped": 0, "failed": 0}
    assert manager.cancel_historical()
    assert manager.status()["job"]["cancel_requested"] is True
    auth.save_cookies({auth.SESSION_COOKIE: "old"}, "tester")
    with StoreContext("tester") as store:
        store.upsert_nutrition(selected.isoformat(), calories=123)
        store.mark_component(selected.isoformat(), "nutrition_diary", complete=True,
                             fetched_at=datetime.now(timezone.utc))
    result = manager.archive_view(selected)
    assert result["found"] is True
    assert result["data"]["nutrition"]["calories"] == 123
    assert "account_id" not in str(result)
