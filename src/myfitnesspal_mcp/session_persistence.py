"""Collect cookies reissued for the authenticated MyFitnessPal web session."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.cookies import CookieError, SimpleCookie

from curl_cffi.requests.exceptions import RequestException

from .auth import SESSION_COOKIE


SESSION_URL = "https://www.myfitnesspal.com/api/auth/session"
COOKIE_DOMAINS = {"myfitnesspal.com", "www.myfitnesspal.com"}
TRANSIENT_COOKIES = {"__cf_bm", "cf_clearance"}


def durable_cookies(session, supplied: dict[str, str]) -> dict[str, str] | None:
    """Keep supplied cookies plus unambiguous persistent replacements."""
    replacements: dict[str, set[str]] = {}
    for cookie in session.cookies.jar:
        if (
            cookie.domain.removeprefix(".").lower() in COOKIE_DOMAINS
            and cookie.path == "/"
            and cookie.name not in TRANSIENT_COOKIES
            and (cookie.name != SESSION_COOKIE or cookie.secure)
            and cookie.expires is not None
            and not cookie.is_expired()
            and cookie.value
        ):
            replacements.setdefault(cookie.name, set()).add(cookie.value)

    if len(replacements.get(SESSION_COOKIE, ())) > 1:
        return None
    return {
        **supplied,
        **{name: next(iter(values)) for name, values in replacements.items() if len(values) == 1},
    }


def _renewed_token(headers, now: datetime) -> str | None:
    """Require an explicit, live replacement rather than an older jar entry."""
    tokens = set()
    for header in headers.get_list("set-cookie"):
        parsed = SimpleCookie()
        parsed.load(header)
        cookie = parsed.get(SESSION_COOKIE)
        if cookie is None:
            continue
        domain = cookie["domain"].removeprefix(".").lower() or "www.myfitnesspal.com"
        if domain not in COOKIE_DOMAINS or cookie["path"] != "/":
            continue
        if not cookie.value or not cookie["secure"]:
            return None
        if cookie["max-age"]:
            if int(cookie["max-age"]) <= 0:
                return None
        elif not cookie["expires"] or parsedate_to_datetime(cookie["expires"]) <= now:
            return None
        tokens.add(cookie.value)
    return next(iter(tokens)) if len(tokens) == 1 else None


def renew_cookies(session, supplied: dict[str, str]) -> dict[str, str] | None:
    """Try to extend a valid session through the client's rate-limited transport."""
    try:
        response = session.get(
            SESSION_URL,
            headers={"Accept": "application/json"},
            allow_redirects=False,
            discard_cookies=True,
        )
        if response.status_code != 200:
            return None
        body = response.json()
        expiration = body.get("expires") if isinstance(body, dict) else None
        if not isinstance(expiration, str):
            return None
        now = datetime.now(timezone.utc)
        if datetime.fromisoformat(expiration.replace("Z", "+00:00")) <= now:
            return None
        token = _renewed_token(response.headers, now)
    except (RequestException, CookieError, TypeError, ValueError):
        return None
    if not token:
        return None
    cookies = durable_cookies(session, supplied)
    return {**cookies, SESSION_COOKIE: token} if cookies else None
