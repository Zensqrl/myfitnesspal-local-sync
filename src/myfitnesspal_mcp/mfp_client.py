import hashlib
import json
import math
import re
import uuid
from contextvars import ContextVar
from http.cookiejar import Cookie, CookieJar

import myfitnesspal
from curl_cffi import requests as cffi_requests
from myfitnesspal.exceptions import MyfitnesspalLoginError

from . import auth, config
from .rate_limit import RateLimitedSession, RequestRateLimiter

RECONNECT_HINT = (
    "MyFitnessPal session expired or not connected. "
    "For a private browser-setup deployment, use its Connect / reconnect page. "
    "For a local uvx installation, run 'uvx mfp-mcp auth' in your own terminal, "
    "then retry."
)


class NotConnectedError(RuntimeError):
    pass


class AuthenticationError(RuntimeError):
    """A request conclusively failed because authentication is invalid."""


class ClientInitializationError(RuntimeError):
    """A sanitized non-authentication client construction failure."""


class ProfileLookupError(MyfitnesspalLoginError):
    """Authentication succeeded but MFP's optional profile lookup failed."""


_diary_document: ContextVar[tuple[object, list] | None] = ContextVar(
    "mfp_diary_document", default=None
)
_REQUIRED_NUTRIENTS = ("calories", "protein", "carbohydrates", "fat")


def _strict_cell_number(cell) -> float | None:
    """Read an explicit diary number without the library's missing-to-zero coercion."""
    spans = cell.xpath("./span[@class='macro-value']")
    if len(spans) > 1:
        return None
    text = (spans[0] if spans else cell).text_content().strip()
    match = re.fullmatch(
        r"((?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?)(?:\s*(?:kcal|kj|mg|g))?",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    value = float(match.group(1).replace(",", ""))
    return value if math.isfinite(value) else None


def is_auth_error(exc: Exception) -> bool:
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, (AuthenticationError, NotConnectedError, MyfitnesspalLoginError)):
            return True
        response = getattr(current, "response", None)
        status = getattr(response, "status_code", None)
        if status is None:
            status = getattr(current, "status_code", None)
        if status in (401, 403):
            return True
        current = current.__cause__ or current.__context__
    return False


class CurlCffiClient(myfitnesspal.Client):
    """myfitnesspal.Client over a curl_cffi browser-impersonating session.

    MyFitnessPal sits behind Cloudflare, which fingerprints the upstream
    cloudscraper transport as a bot and 403s even with valid cookies. A real
    Chrome TLS/JA3 fingerprint passes with just the NextAuth session cookie.
    """

    def __init__(
        self,
        cookiejar: CookieJar,
        username: str | None = None,
        impersonate: str | None = None,
    ):
        self._username_override = username
        self._client_instance_id = uuid.uuid4()
        self._request_counter = 0
        self._log_requests_to = None
        self.unit_aware = False
        session = cffi_requests.Session(
            impersonate=impersonate or config.impersonate(),
            timeout=config.request_timeout(),
        )
        self.session = RateLimitedSession(session, get_request_limiter())
        self.session.cookies.update(cookiejar)
        try:
            self._auth_data = self._get_auth_data()
            self._user_metadata = self._get_user_metadata()
        except Exception:
            self.session.close()
            raise

    def _get_user_metadata(self):
        """MFP's v2 users endpoint 500s for some accounts; fall back to the
        configured username, which is all the diary URLs need."""
        self.profile_lookup_fallback = False
        try:
            meta = super()._get_user_metadata()
            if meta and meta.get("username"):
                return meta
        except MyfitnesspalLoginError:
            raise
        except Exception:
            pass
        username = self._username_override or auth.saved_username()
        if not username:
            raise ProfileLookupError(
                "Authenticated, but couldn't read your MyFitnessPal profile. "
                "Set MFP_USERNAME to your MyFitnessPal username (not email) and retry."
            )
        self.profile_lookup_fallback = True
        return {"username": username}

    def _get_url_for_date(self, date, username, friend_username=None):
        # Keep the archive/credential identity unchanged. A separately pinned
        # routing hint applies only to this authenticated principal's own diary.
        if friend_username is None and username == self.effective_username:
            path = config.account_data_dir(username) / "diary-username.json"
            if path.exists():
                hint = json.loads(path.read_text(encoding="utf-8"))
                principal = hashlib.sha256(str(self.user_id).encode()).hexdigest()
                route = hint.get("username", "")
                if hint.get("principal_sha256") != principal:
                    raise ClientInitializationError("Diary routing account mismatch.")
                if not isinstance(route, str) or not route or any(c in route for c in "@/?#\\"):
                    raise ClientInitializationError("Invalid diary username routing hint.")
                username = route
        return super()._get_url_for_date(date, username, friend_username)

    def _get_goals(self, document):
        capture = _diary_document.get()
        if capture is not None and capture[0] is self:
            capture[1].append(document)
        return super()._get_goals(document)

    def get_date(self, *args, **kwargs):
        # Preserve the pinned client's date parsing, routed URL and single diary
        # request. Capture its goal document only for this own-diary call.
        if (
            "friend_username" in kwargs
            or kwargs.get("username", self.effective_username) != self.effective_username
        ):
            return super().get_date(*args, **kwargs)
        documents = []
        token = _diary_document.set((self, documents))
        try:
            day = super().get_date(*args, **kwargs)
        finally:
            _diary_document.reset(token)
        if (
            len(documents) == 1
            and not any(meal.entries for meal in day.meals)
            and not day.totals
        ):
            totals = self._explicit_empty_diary_totals(documents[0], day.goals)
            if totals:
                # myfitnesspal 2.1.2 computes this cache only from food entries.
                # Its empty result omits the explicitly reported zero totals.
                day._totals = totals
        return day

    def _explicit_empty_diary_totals(self, document, parsed_goals) -> dict[str, float]:
        rows = document.xpath("//tr[@class='total']")
        if len(rows) != 1:
            return {}
        total_row = rows[0]
        goal_row = total_row.getnext()
        if goal_row is None or set(goal_row.get("class", "").split()) != {"total", "alt"}:
            return {}
        total_cells = total_row.findall("td")
        goal_cells = goal_row.findall("td")
        if (
            not total_cells or not goal_cells
            or len(total_cells) != len(goal_cells)
            or total_cells[0].text_content().strip().casefold() != "totals"
            or goal_cells[0].text_content().strip().casefold() != "your daily goal"
        ):
            return {}
        tables = total_row.xpath("ancestor::table[1]")
        if not tables or tables[0].xpath(".//*[@data-food-entry-id]"):
            return {}
        headers = tables[0].xpath(".//tr[@class='meal_header']")
        if not headers:
            return {}
        # The site puts the units in separate subtitle elements inside the
        # headers. Match the pinned client's parsing of the nutrient name.
        fields = [
            self._get_full_name(cell.text or "")
            for cell in headers[0].findall("td")[1:]
        ]
        if any(fields.count(key) != 1 for key in _REQUIRED_NUTRIENTS):
            return {}
        totals = {}
        for index, key in enumerate(fields, start=1):
            if not key or index >= len(total_cells):
                continue
            total = _strict_cell_number(total_cells[index])
            if total is not None:
                if total != 0 or key in totals:
                    return {}
                totals[key] = total
            if key in _REQUIRED_NUTRIENTS:
                if index >= len(goal_cells):
                    return {}
                goal = _strict_cell_number(goal_cells[index])
                if goal is None or parsed_goals.get(key) != goal:
                    return {}
        if any(key not in totals for key in _REQUIRED_NUTRIENTS):
            return {}
        return totals


def cookies_to_jar(cookies: dict[str, str]) -> CookieJar:
    jar = CookieJar()
    for name, value in cookies.items():
        jar.set_cookie(
            Cookie(
                version=0,
                name=name,
                value=value,
                port=None,
                port_specified=False,
                domain=".myfitnesspal.com",
                domain_specified=True,
                domain_initial_dot=True,
                path="/",
                path_specified=True,
                secure=True,
                expires=None,
                discard=False,
                comment=None,
                comment_url=None,
                rest={},
                rfc2109=False,
            )
        )
    return jar


def build_client(
    cookies: dict[str, str],
    username: str | None = None,
    impersonate: str | None = None,
) -> CurlCffiClient:
    return CurlCffiClient(
        cookies_to_jar(cookies), username=username, impersonate=impersonate
    )


_client: CurlCffiClient | None = None
_client_key: str | None = None
_request_limiter: RequestRateLimiter | None = None


def get_request_limiter() -> RequestRateLimiter:
    """Return the process-wide limiter used by every MFP HTTP session."""
    global _request_limiter
    if _request_limiter is None:
        _request_limiter = RequestRateLimiter(
            config.rate_limit_requests_per_minute(),
            burst=config.rate_limit_burst(),
            jitter_seconds=config.rate_limit_jitter_seconds(),
        )
    return _request_limiter


def _credentials_key(cookies: dict[str, str], username: str | None) -> str:
    encoded = json.dumps([username, sorted(cookies.items())], separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def get_client() -> CurlCffiClient:
    global _client, _client_key
    cookies = auth.load_cookies()
    if not cookies:
        raise NotConnectedError(RECONNECT_HINT)
    username = auth.saved_username()
    key = _credentials_key(cookies, username)
    if _client is not None and _client_key == key:
        return _client
    if _client is not None:
        reset()
    try:
        _client = build_client(cookies, username=username)
        _client_key = key
    except NotConnectedError:
        raise
    except Exception as exc:
        if is_auth_error(exc):
            raise AuthenticationError(RECONNECT_HINT) from exc
        raise ClientInitializationError("Could not initialize the MyFitnessPal client.") from exc
    return _client


def reset() -> None:
    global _client, _client_key
    old_client = _client
    _client = None
    _client_key = None
    session = getattr(old_client, "session", None)
    close = getattr(session, "close", None)
    if callable(close):
        close()
