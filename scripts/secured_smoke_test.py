"""Verify the secured CNC Servis demo through its nginx web origin (ENG-14)."""

from __future__ import annotations

import argparse
import getpass
import http.cookiejar
import json
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN201
        return None


def verify(web: str, username: str, password: str, token: str, timeout: float) -> None:
    from smoke_test import HDF_READING, Api, Failed, wait_for

    class Client(Api):
        def __init__(self, bearer: str = "") -> None:
            super().__init__(web + "/api/v1")
            self.bearer = bearer
            self.csrf = ""
            self.opener = urllib.request.build_opener(
                NoRedirect(),
                urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            )

        def call(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
            headers = {"Accept": "application/json", "Origin": web}
            if self.csrf:
                headers["X-CSRF-Token"] = self.csrf
            if self.bearer:
                headers["Authorization"] = f"Bearer {self.bearer}"
            data = None
            if body is not None:
                headers["Content-Type"] = "application/json"
                data = json.dumps(body).encode()
            request = urllib.request.Request(
                self.base + path, data, headers, method=method
            )
            try:
                with self.opener.open(request, timeout=15) as response:
                    return response.status, json.loads(response.read() or b"null")
            except urllib.error.HTTPError as error:
                return error.code, None

        def login(self, login_name: str, secret: str, role: str) -> None:
            response = self.ok(
                "POST", "/auth/login", {"username": login_name, "password": secret}
            )
            self.csrf = response["csrf_token"]
            require(
                self.ok("GET", "/auth/session")["account"]["role"] == role,
                f"role: {role}",
            )

        def ok(
            self, method: str, path: str, body: Any = None, status: int = 200
        ) -> Any:
            code, out = self.call(method, path, body)
            if code != status:
                raise Failed(f"{method} {path} returned {code}, expected {status}")
            return out

    def require(condition: bool, message: str) -> None:
        if not condition:
            raise Failed(message)

    public, admin, dispatcher, simulator = Client(), Client(), Client(), Client(token)
    with public.opener.open(web, timeout=15) as response:
        require(
            response.status == 200 and b'id="root"' in response.read(),
            "nginx SPA entry point",
        )
    health = public.ok("GET", "/health")
    require(
        health.get("db") and health.get("model_version"), "database and model ready"
    )
    public.ok("POST", "/machines", {}, 401)
    simulator.ok("GET", "/machines")
    simulator.ok("GET", "/accounts", status=403)
    print("PASS: nginx, health, anonymous writes and simulator scope", flush=True)

    admin.login(username, password, "admin")
    suffix = secrets.token_hex(4)
    temporary_user = f"smoke-{suffix}"
    temporary_password = secrets.token_urlsafe(24)
    account_input = {
        "username": temporary_user,
        "password": temporary_password,
        "role": "dispatcher",
    }
    csrf, admin.csrf = admin.csrf, ""
    admin.ok("POST", "/accounts", account_input, 403)
    admin.csrf = csrf
    account = admin.ok("POST", "/accounts", account_input, 201)
    try:
        dispatcher.login(temporary_user, temporary_password, "dispatcher")
        dispatcher.ok("GET", "/accounts", status=403)
        dispatcher.ok("POST", "/machines", {}, 403)
        print(
            "PASS: admin account creation, CSRF check and dispatcher restrictions",
            flush=True,
        )

        customers = admin.ok("GET", "/customers")
        require(bool(customers), "customer seed is missing")
        code = f"SMOKE-{suffix.upper()}"
        fields = {
            "code": code,
            "name": "Smoke machine",
            "model": "Test mill",
            "customer_id": customers[0]["id"],
            "criticality": "B",
            "quality_variant": "M",
        }
        new = admin.ok("POST", "/machines", fields, 201)
        path = f"/machines/{new['id']}"
        admin.ok("POST", "/machines", fields, 409)
        admin.ok("PATCH", f"{path}/record", {"name": "Smoke machine edited"})
        require(
            admin.ok("GET", path)["name"] == "Smoke machine edited",
            "machine name was not updated",
        )
        wait_for(
            "simulator reading for the new active machine",
            timeout,
            lambda: next(
                (
                    row["latest_reading"]
                    for row in simulator.ok("GET", "/machines")
                    if row["id"] == new["id"]
                ),
                None,
            ),
        )
        print(
            "PASS: machine creation, duplicate rejection, edit and simulator discovery",
            flush=True,
        )

        dispatcher.ok("PATCH", path, {"sim_scenario": "overheat"})
        recommendation = wait_for(
            "primary recommendation after scenario change",
            timeout,
            lambda: next(
                (
                    row
                    for row in dispatcher.ok(
                        "GET",
                        f"/recommendations?machine_id={new['id']}&status=proposed",
                    )
                    if row["is_primary"]
                ),
                None,
            ),
        )
        technicians = dispatcher.ok("GET", "/technicians")
        require(bool(technicians), "technician seed is missing")
        order = dispatcher.ok(
            "POST",
            f"/recommendations/{recommendation['id']}/accept",
            {"technician_id": technicians[0]["id"]},
        )
        admin.ok("POST", f"{path}/archive", {}, 409)
        dispatcher.ok("PATCH", f"/work-orders/{order['id']}", {"status": "in_progress"})
        done = dispatcher.ok(
            "POST",
            f"/work-orders/{order['id']}/complete",
            {"actual_cost_eur": 50, "notes": "Secured demo smoke test"},
        )
        require(done["status"] == "done", "work order did not complete")
        print(
            "PASS: dispatcher scenario, recommendation, archive guard and completion",
            flush=True,
        )

        archived = admin.ok("POST", f"{path}/archive", {})
        require(bool(archived["archived_at"]), "archive timestamp is missing")
        require(
            any(
                row["id"] == new["id"]
                for row in dispatcher.ok("GET", "/machines/archived")
            ),
            "archived machine missing from historical index",
        )
        require(
            all(row["id"] != new["id"] for row in simulator.ok("GET", "/machines")),
            "archived machine present in simulator fleet",
        )
        simulator.ok(
            "POST", f"{path}/readings", dict(HDF_READING, source="simulator"), 409
        )
        history = dispatcher.ok("GET", f"{path}/readings?limit=1")
        require(bool(history), "historical reading missing after archive")
        time.sleep(20)
        require(
            history == dispatcher.ok("GET", f"{path}/readings?limit=1"),
            "readings advanced after archive",
        )
        print("PASS: archived history retained and telemetry stopped", flush=True)
    finally:
        original_error = sys.exception()
        try:
            admin.ok("POST", f"/accounts/{account['id']}/disable", {}, 204)
        except Exception as cleanup_error:
            if original_error is None:
                raise
            original_error.add_note(
                f"Could not disable the disposable account: {cleanup_error}"
            )
    dispatcher.ok("GET", "/auth/session", status=401)
    admin.ok("POST", "/auth/logout", {}, 204)
    admin.ok("GET", "/auth/session", status=401)
    print(
        "PASS: account disable and logout revoke their sessions",
        flush=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--web",
        required=True,
        help="nginx web origin (http://localhost:8080 or Azure HTTPS)",
    )
    parser.add_argument("--admin", required=True, help="provisioned admin username")
    parser.add_argument(
        "--timeout",
        type=float,
        default=180,
        help="seconds for each simulator readiness check",
    )
    args = parser.parse_args()
    parsed = urllib.parse.urlsplit(args.web)
    if (
        not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or args.timeout <= 0
        or not (
            parsed.scheme == "https"
            or parsed.scheme == "http"
            and parsed.hostname in ("localhost", "127.0.0.1", "::1")
        )
    ):
        parser.error(
            "Use an HTTPS web origin or a loopback HTTP origin, and a positive timeout."
        )
    try:
        from smoke_test import Failed
    except ImportError:
        print(
            "scripts/smoke_test.py must be next to this script.",
            file=sys.stderr,
        )
        return 2
    password = getpass.getpass("Admin password: ")
    token = getpass.getpass("Simulator bearer token: ")
    if not password or not token:
        parser.error("Both credentials are required.")
    try:
        verify(args.web.rstrip("/"), args.admin, password, token, args.timeout)
    except (Failed, OSError, urllib.error.URLError, ValueError, KeyError) as error:
        print(f"FAILED: {error}", file=sys.stderr)
        for note in getattr(error, "__notes__", ()):
            print(note, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
