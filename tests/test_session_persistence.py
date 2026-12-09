from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace

import pytest
from curl_cffi.requests.exceptions import RequestException

from conftest import FakeResponse, FakeSession
from myfitnesspal_mcp import auth, mfp_client, session_persistence


SESSION = auth.SESSION_COOKIE


def session_with_cookies(*entries):
    session = FakeSession()
    jar = mfp_client.cookies_to_jar({})
    for name, value, domain, path, lifetime in entries:
        cookie = next(iter(mfp_client.cookies_to_jar({name: value})))
        cookie.domain = domain
        cookie.path = path
        if lifetime is not None:
            cookie.expires = int(datetime.now(timezone.utc).timestamp()) + lifetime
        jar.set_cookie(cookie)
    session.cookies = SimpleNamespace(jar=jar)
    return session


def renewal_response(session, headers, status=200, *, expires=True):
    future = datetime.now(timezone.utc) + timedelta(days=30)
    response = FakeResponse(status_code=status, json_data={"expires": future.isoformat()} if expires else {})
    response.headers = SimpleNamespace(get_list=lambda name: headers if name == "set-cookie" else [])
    session.route("GET", "/api/auth/session", response)
    return future


def test_selects_rotated_root_cookies_from_myfitnesspal():
    session = session_with_cookies(
        (SESSION, "supplied", ".myfitnesspal.com", "/", None),
        (SESSION, "updated", "www.myfitnesspal.com", "/", 3600),
        ("remember_me", "new", ".myfitnesspal.com", "/", 3600),
        ("expired", "old", "www.myfitnesspal.com", "/", -3600),
        ("scoped", "narrow", "www.myfitnesspal.com", "/account", 3600),
        ("other", "unrelated", "othermyfitnesspal.com", "/", 3600),
        ("__cf_bm", "transient", ".myfitnesspal.com", "/", 3600),
        ("cf_clearance", "transient", ".myfitnesspal.com", "/", 3600),
    )
    assert session_persistence.durable_cookies(session, {SESSION: "supplied", "p": "kept"}) == {
        SESSION: "updated", "p": "kept", "remember_me": "new",
    }


def test_conflicting_session_cookies_are_not_selected():
    session = session_with_cookies(
        (SESSION, "one", ".myfitnesspal.com", "/", 3600),
        (SESSION, "two", "www.myfitnesspal.com", "/", 3600),
    )
    assert session_persistence.durable_cookies(session, {SESSION: "supplied"}) is None


def test_renewal_requires_an_explicit_set_cookie_and_preserves_the_live_jar():
    session = session_with_cookies(
        (SESSION, "supplied", ".myfitnesspal.com", "/", None),
        ("remember_me", "validated", ".myfitnesspal.com", "/", 3600),
    )
    headers = []
    future = renewal_response(session, headers)
    headers.append(f"{SESSION}=renewed; Path=/; Secure; Expires={format_datetime(future, usegmt=True)}")
    assert session_persistence.renew_cookies(session, {SESSION: "supplied"}) == {
        SESSION: "renewed", "remember_me": "validated",
    }
    assert session.calls == [(
        "GET", session_persistence.SESSION_URL,
        {"headers": {"Accept": "application/json"}, "allow_redirects": False, "discard_cookies": True},
    )]
    assert {cookie.value for cookie in session.cookies.jar if cookie.name == SESSION} == {"supplied"}


@pytest.mark.parametrize("headers,status,expires", [
    ([], 200, True),
    ([f"{SESSION}=; Path=/; Secure; Max-Age=0"], 200, True),
    ([f"{SESSION}=new; Domain=othermyfitnesspal.com; Path=/; Secure; Max-Age=3600"], 200, True),
    ([f"{SESSION}=new; Path=/api; Secure; Max-Age=3600"], 200, True),
    ([f"{SESSION}=new; Path=/; Secure; Max-Age=3600"], 403, True),
    ([f"{SESSION}=new; Path=/; Secure; Max-Age=3600"], 200, False),
])
def test_rejected_or_inconclusive_responses_keep_the_old_session(headers, status, expires):
    session = session_with_cookies((SESSION, "supplied", ".myfitnesspal.com", "/", 3600))
    renewal_response(session, headers, status, expires=expires)
    assert session_persistence.renew_cookies(session, {SESSION: "supplied"}) is None


def test_network_failure_is_an_inconclusive_renewal(monkeypatch):
    session = session_with_cookies()

    def fail(*args, **kwargs):
        raise RequestException("synthetic transport failure")

    monkeypatch.setattr(session, "get", fail)
    assert session_persistence.renew_cookies(session, {SESSION: "supplied"}) is None
