"""Sign-in, roles and user accounts (ARCH-14, SPEC §3)."""

from __future__ import annotations

import io
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session
from support import OVERHEAT, Fakes, count

from app import accounts
from app.api.v1.auth import get_login_limiter
from app.core.config import Settings, get_settings
from app.main import app
from app.models import Account, AccountSession, Machine
from app.schemas.auth import AccountCreate, AccountRole
from app.services import auth_service
from app.services.auth_service import LoginLimiter
from app.services.errors import TooManyRequestsError
from app.sim.runner import SimSettings, auth_headers

API = "/api/v1"
ORIGIN = "http://web.test"
PASSWORD = "correct horse battery"
TOKEN = "simulator-token-of-the-tests-0123456789"

PUBLIC = {("get", "/health"), ("post", "/auth/login")}
SIMULATOR_ONLY = {
    ("post", "/machines/{id}/readings"),
    ("post", "/machines/{id}/events"),
}
ADMIN_ONLY = {
    ("get", "/accounts"),
    ("post", "/accounts"),
    ("post", "/accounts/{id}/disable"),
    ("post", "/machines"),
    ("patch", "/machines/{id}/record"),
    ("post", "/machines/{id}/archive"),
}
OPERATIONS = sorted(
    (method, path.removeprefix(API))
    for path, ops in app.openapi()["paths"].items()
    for method in ops
)


@pytest.fixture(autouse=True)
def secured(db: Session, client: TestClient) -> Iterator[None]:
    settings = Settings(
        auth_enabled=True,
        simulator_token=TOKEN,
        trusted_origins=ORIGIN,
        session_cookie_secure=False,
    )
    limiter = LoginLimiter()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_login_limiter] = lambda: limiter
    db.execute(text("TRUNCATE accounts CASCADE"))
    yield
    del app.dependency_overrides[get_settings]
    del app.dependency_overrides[get_login_limiter]


def _account(db: Session, username: str, role: str) -> Account:
    return auth_service.create_account(
        db,
        AccountCreate(username=username, password=PASSWORD, role=AccountRole(role)),
    )


def _login(client: TestClient, username: str, password: str = PASSWORD) -> Any:
    return client.post(
        f"{API}/auth/login", json={"username": username, "password": password}
    )


SignIn = Callable[[str], TestClient]


@pytest.fixture
def sign_in(db: Session, client: TestClient) -> SignIn:
    """A new browser signed in with the given role; the username is the role."""

    def browser(role: str) -> TestClient:
        if db.scalar(select(Account).where(Account.username == role)) is None:
            _account(db, role, role)
        c = TestClient(app)
        r = _login(c, role)
        assert r.status_code == 200, r.text
        c.headers.update({"X-CSRF-Token": r.json()["csrf_token"], "Origin": ORIGIN})
        return c

    return browser


@pytest.fixture
def simulator(client: TestClient) -> TestClient:
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


Operation = tuple[str, str]


def _answering(status: int, client: Callable[[], TestClient]) -> set[Operation]:
    """The operations that answer with ``status``, each from a new client."""
    found = set()
    for method, path in OPERATIONS:
        url = API + path.replace("{id}", "999999")
        body = None if method == "get" else {}
        if client().request(method, url, json=body).status_code == status:
            found.add((method, path))
    return found


# --- who may do what ---


def test_anonymous_can_use_only_the_public_endpoints(
    client: TestClient, fakes: Fakes
) -> None:
    assert _answering(401, lambda: client) == set(OPERATIONS) - PUBLIC


def test_the_assistant_needs_a_sign_in(
    client: TestClient, sign_in: SignIn, simulator: TestClient
) -> None:
    body = {"messages": [{"role": "user", "content": "How is the fleet?"}]}

    assert client.post(f"{API}/assistant/chat", json=body).status_code == 401
    assert simulator.post(f"{API}/assistant/chat", json=body).status_code == 403
    # Signed in, it reaches the assistant (503: no GROQ_API_KEY in the tests).
    assert (
        sign_in("dispatcher").post(f"{API}/assistant/chat", json=body).status_code
        != 401
    )


def test_dispatcher_cannot_manage_accounts_or_send_telemetry(
    sign_in: SignIn, fakes: Fakes
) -> None:
    forbidden = _answering(403, lambda: sign_in("dispatcher"))
    assert forbidden == SIMULATOR_ONLY | ADMIN_ONLY


def test_admin_can_do_everything_but_send_telemetry(
    sign_in: SignIn, fakes: Fakes
) -> None:
    assert _answering(403, lambda: sign_in("admin")) == SIMULATOR_ONLY


def test_simulator_can_only_read_the_fleet_and_send_telemetry(
    simulator: TestClient, fakes: Fakes
) -> None:
    allowed = SIMULATOR_ONLY | PUBLIC | {("get", "/machines")}
    assert _answering(403, lambda: simulator) == set(OPERATIONS) - allowed


def test_simulator_ingests_readings(
    simulator: TestClient, fakes: Fakes, machine: Machine
) -> None:
    r = simulator.post(f"{API}/machines/{machine.id}/readings", json=OVERHEAT)

    assert r.status_code == 201, r.text


@pytest.mark.parametrize("header", ["Bearer wrong", "Bearer ", "Basic abc", TOKEN])
def test_wrong_bearer_token_is_401_even_with_a_session(
    sign_in: SignIn, header: str
) -> None:
    r = sign_in("admin").get(f"{API}/machines", headers={"Authorization": header})

    assert r.status_code == 401


def test_no_simulator_token_configured_means_no_access(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        auth_enabled=True, simulator_token=""
    )

    r = client.get(f"{API}/machines", headers={"Authorization": "Bearer "})

    assert r.status_code == 401


def test_the_runner_sends_the_token_only_when_there_is_one() -> None:
    headers = auth_headers(SimSettings(simulator_token=TOKEN))
    assert headers == {"Authorization": f"Bearer {TOKEN}"}
    assert auth_headers(SimSettings(simulator_token="")) == {}


def test_auth_is_on_by_default_and_short_tokens_are_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("AUTH_ENABLED", "SESSION_COOKIE_SECURE"):
        monkeypatch.delenv(name, raising=False)
    assert Settings().auth_enabled
    assert Settings().session_cookie_secure

    with pytest.raises(ValidationError) as exc:
        Settings(simulator_token="short-secret")
    assert "short-secret" not in str(exc.value)


# --- sign-in and sessions ---


def test_sign_in_sets_a_protected_cookie(db: Session, client: TestClient) -> None:
    account = _account(db, "jana", "dispatcher")
    app.dependency_overrides[get_settings] = lambda: Settings(
        auth_enabled=True, session_cookie_secure=True
    )

    r = _login(client, "  JANA ")

    assert r.status_code == 200, r.text
    identity = {"id": account.id, "username": "jana", "role": "dispatcher"}
    assert r.json()["account"] == identity
    expires_in = datetime.fromisoformat(r.json()["expires_at"]) - datetime.now(UTC)
    assert timedelta(hours=7, minutes=59) < expires_in <= timedelta(hours=8)
    cookie = r.headers["set-cookie"]
    for attribute in ("HttpOnly", "Secure", "SameSite=lax", "Path=/api/v1"):
        assert attribute in cookie
    assert r.headers["cache-control"] == "no-store"


def test_secrets_are_stored_only_as_hashes(db: Session, client: TestClient) -> None:
    account = _account(db, "jana", "dispatcher")
    _login(client, "jana")

    assert account.password_hash.startswith("$argon2id$")
    stored = db.scalars(select(AccountSession.token_hash)).one()
    assert stored != client.cookies["cnc_session"]
    assert len(stored) == 64


def test_the_session_survives_a_page_reload(sign_in: SignIn) -> None:
    c = sign_in("dispatcher")

    r = c.get(f"{API}/auth/session")

    assert r.status_code == 200, r.text
    assert r.json()["csrf_token"] == c.headers["X-CSRF-Token"]
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    ("username", "password"),
    [("jana", "wrong password"), ("nobody", PASSWORD), ("disabled", PASSWORD)],
)
def test_invalid_credentials_all_look_the_same(
    db: Session, client: TestClient, username: str, password: str
) -> None:
    _account(db, "jana", "dispatcher")
    _account(db, "disabled", "dispatcher").disabled_at = datetime.now(UTC)
    db.flush()

    r = _login(client, username, password)

    assert r.status_code == 401
    assert r.json() == {"detail": "invalid username or password"}
    assert "set-cookie" not in r.headers
    assert count(db, AccountSession) == 0


def test_sign_out_revokes_the_session(sign_in: SignIn) -> None:
    c = sign_in("dispatcher")
    cookie = c.cookies["cnc_session"]

    assert c.post(f"{API}/auth/logout").status_code == 204

    assert "cnc_session" not in c.cookies
    stolen = TestClient(app, cookies={"cnc_session": cookie})
    assert stolen.get(f"{API}/machines").status_code == 401


def test_expired_session_is_401_and_gets_deleted(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    c = sign_in("dispatcher")
    past = datetime.now(UTC) - timedelta(seconds=1)
    db.execute(update(AccountSession).values(expires_at=past))

    assert c.get(f"{API}/auth/session").status_code == 401

    _login(client, "dispatcher")
    assert count(db, AccountSession) == 1


def test_too_many_failed_sign_ins_are_429(db: Session, client: TestClient) -> None:
    _account(db, "jana", "dispatcher")
    _account(db, "peter", "dispatcher")

    codes = [_login(client, "jana", "wrong").status_code for _ in range(11)]

    assert codes == [401] * 10 + [429]
    assert _login(client, "JANA").status_code == 429
    assert _login(client, "peter").status_code == 200


def test_the_limit_ends_with_the_window_and_with_a_success() -> None:
    now = 0.0
    limiter = LoginLimiter(limit=2, window=60, clock=lambda: now)

    limiter.attempt("jana")
    limiter.success("jana")
    limiter.attempt("jana")
    limiter.attempt("jana")
    with pytest.raises(TooManyRequestsError):
        limiter.attempt("jana")
    now = 61.0
    limiter.attempt("jana")


# --- requests from other sites (CSRF) ---


@pytest.mark.parametrize("csrf", [None, "", "wrong"])
def test_changes_need_the_csrf_token(sign_in: SignIn, csrf: str | None) -> None:
    c = sign_in("admin")
    del c.headers["X-CSRF-Token"]
    headers = {} if csrf is None else {"X-CSRF-Token": csrf}

    r = c.post(f"{API}/auth/logout", headers=headers)

    assert r.status_code == 403
    assert c.get(f"{API}/auth/session").status_code == 200  # still signed in


def test_the_csrf_token_of_another_session_is_refused(sign_in: SignIn) -> None:
    first, second = sign_in("admin"), sign_in("admin")
    first.headers["X-CSRF-Token"] = second.headers["X-CSRF-Token"]

    assert first.post(f"{API}/auth/logout").status_code == 403


@pytest.mark.parametrize("origin", ["http://evil.test", "null", ORIGIN + ".evil.test"])
def test_changes_from_another_site_are_refused(
    db: Session, client: TestClient, sign_in: SignIn, origin: str
) -> None:
    c = sign_in("admin")
    assert c.post(f"{API}/auth/logout", headers={"Origin": origin}).status_code == 403

    r = client.post(
        f"{API}/auth/login",
        json={"username": "admin", "password": PASSWORD},
        headers={"Origin": origin},
    )
    assert r.status_code == 403
    assert "set-cookie" not in r.headers


def test_sign_in_takes_only_json(db: Session, client: TestClient) -> None:
    _account(db, "jana", "dispatcher")  # an HTML form of another site sends text/plain

    r = client.post(
        f"{API}/auth/login",
        content=f'{{"username": "jana", "password": "{PASSWORD}"}}',
        headers={"Content-Type": "text/plain"},
    )

    assert r.status_code == 422


# --- accounts ---


def test_admin_creates_an_account_that_can_sign_in(
    client: TestClient, sign_in: SignIn
) -> None:
    body = {"username": " Jana ", "password": PASSWORD, "role": "dispatcher"}

    r = sign_in("admin").post(f"{API}/accounts", json=body)

    assert r.status_code == 201, r.text
    created = r.json()
    assert (created["username"], created["disabled_at"]) == ("jana", None)
    assert set(created) == {"id", "username", "role", "disabled_at"}
    assert _login(client, "jana").status_code == 200


def test_usernames_are_unique(sign_in: SignIn) -> None:
    body = {"username": "ADMIN", "password": PASSWORD, "role": "dispatcher"}

    r = sign_in("admin").post(f"{API}/accounts", json=body)

    assert (r.status_code, r.json()) == (409, {"detail": "username_taken"})


@pytest.mark.parametrize(
    "change",
    [
        {"password": "eleven char"},
        {"password": "x" * 129},
        {"username": ""},
        {"username": "x" * 65},
        {"username": "jana nová"},
        {"role": "simulator"},
    ],
)
def test_invalid_accounts_are_422(sign_in: SignIn, change: dict[str, str]) -> None:
    body = {"username": "jana", "password": PASSWORD, "role": "dispatcher", **change}

    assert sign_in("admin").post(f"{API}/accounts", json=body).status_code == 422


def test_disabling_an_account_signs_it_out(
    db: Session, client: TestClient, sign_in: SignIn
) -> None:
    admin, dispatcher = sign_in("admin"), sign_in("dispatcher")
    target = db.scalars(select(Account).where(Account.username == "dispatcher")).one()

    for _ in range(2):  # repeating it changes nothing
        r = admin.post(f"{API}/accounts/{target.id}/disable", json={})
        assert r.status_code == 204, r.text

    assert dispatcher.get(f"{API}/machines").status_code == 401
    assert _login(client, "dispatcher").status_code == 401
    listed = {a["username"]: a for a in admin.get(f"{API}/accounts").json()}
    assert listed["dispatcher"]["disabled_at"] is not None
    assert listed["admin"]["disabled_at"] is None


def test_admin_cannot_disable_themselves(db: Session, sign_in: SignIn) -> None:
    admin = sign_in("admin")
    own = db.scalars(select(Account)).one()

    r = admin.post(f"{API}/accounts/{own.id}/disable", json={})

    assert (r.status_code, r.json()) == (409, {"detail": "cannot_disable_self"})


def test_the_last_admin_cannot_be_disabled(db: Session) -> None:
    # Two admins disabling each other at once: the second one comes here.
    last = _account(db, "admin", "admin")

    with pytest.raises(auth_service.ConflictError, match="last_admin"):
        auth_service.disable_account(db, last.id, by_account_id=None)


def test_unknown_account_is_404(sign_in: SignIn) -> None:
    r = sign_in("admin").post(f"{API}/accounts/999999/disable", json={})
    assert r.status_code == 404


# --- operator commands ---


def _run(
    db: Session, monkeypatch: pytest.MonkeyPatch, *argv: str, password: str = ""
) -> str:
    monkeypatch.setattr("sys.stdin", io.StringIO(f"{password}\n"))
    return accounts.run(db, accounts.parse(argv))


def test_operator_creates_the_first_admin(
    db: Session, client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = _run(db, monkeypatch, "create", "Samuel", password=PASSWORD)

    assert out == "created admin samuel"
    assert _login(client, "samuel").json()["account"]["role"] == "admin"


def test_a_new_password_revokes_the_sessions(
    db: Session,
    client: TestClient,
    sign_in: SignIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    browser = sign_in("dispatcher")
    new = "another long password"

    _run(db, monkeypatch, "reset-password", "dispatcher", password=new)

    assert browser.get(f"{API}/machines").status_code == 401
    assert _login(client, "dispatcher").status_code == 401
    assert _login(client, "dispatcher", new).status_code == 200


def test_a_new_role_revokes_the_sessions(
    db: Session, sign_in: SignIn, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser = sign_in("admin")

    _run(db, monkeypatch, "set-role", "admin", "dispatcher")

    assert browser.get(f"{API}/accounts").status_code == 401
    assert sign_in("admin").get(f"{API}/accounts").status_code == 403


def test_operator_passwords_follow_the_same_rules_and_stay_secret(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("my-secret\n"))

    assert accounts.main(["create", "jana"]) == 1

    err = capsys.readouterr().err
    assert "password" in err
    assert "my-secret" not in err


# --- sign-in switched off (local development) ---


def test_without_auth_everyone_is_a_local_admin(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(auth_enabled=False)

    assert client.get(f"{API}/accounts").status_code == 200
    session = client.get(f"{API}/auth/session").json()
    assert session["account"] == {"id": 0, "username": "local", "role": "admin"}
    assert client.post(f"{API}/auth/logout").status_code == 204
