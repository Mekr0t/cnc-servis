"""End-to-end smoke test of a running stack, only through the REST API (ARCH-10).

Walks the demo (PLAN §8): the model is loaded, the simulator sends readings,
a fault scenario produces a recommendation, the dispatcher accepts it and the
completed work order brings the machine back to ``ok``. It also posts one
reading of a clear heat-dissipation failure, like a gateway would.

Standard library only, so it runs inside the api container and needs nothing
on the host but Docker (the same in bash and PowerShell):

    docker compose cp scripts/smoke_test.py api:/tmp/smoke_test.py
    docker compose exec api python /tmp/smoke_test.py

or against any deployment (Azure included):

    python scripts/smoke_test.py --api https://<host>/api/v1

Where sign-in is on (SPEC §3), add ``--user NAME`` and set the environment
variables ``SMOKE_PASSWORD`` and ``SIMULATOR_TOKEN``.

It changes data (one scenario, one recommendation, one work order): run it on
a demo database, not on one you care about. Exit code 0 = every check passed.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any

# One reading of a clear heat-dissipation failure (ΔT < 8.6 K, rpm < 1380):
# the trained model gives p ≈ 1 and P1 for it.
HDF_READING = {
    "air_temp_k": 302.0,
    "process_temp_k": 310.5,
    "rotational_speed_rpm": 1350,
    "torque_nm": 55.0,
    "tool_wear_min": 120,
    "source": "manual",
}
GATEWAY_MACHINE = "CNC-01"
SCENARIO_MACHINE = "CNC-03"
SCENARIO = "overheat"
# The engine acts on a failure signal confirmed over CONFIRM_PREDICTIONS (3)
# consecutive predictions (SPEC §5.3); a simulator reading may slip in between.
GATEWAY_ATTEMPTS = 6


class Api:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        self.headers = {"Content-Type": "application/json"}
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def sign_in(self, username: str, password: str) -> None:
        body = {"username": username, "password": password}
        session = self.ok("POST", "/auth/login", body)
        self.headers["X-CSRF-Token"] = session["csrf_token"]

    def call(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(
            self.base + path,
            data=data,
            method=method,
            headers=self.headers,
        )
        try:
            with self.opener.open(req, timeout=30) as r:
                return r.status, json.loads(r.read() or b"null")
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read() or b"null")

    def ok(self, method: str, path: str, body: Any = None, status: int = 200) -> Any:
        code, out = self.call(method, path, body)
        if code != status:
            raise Failed(f"{method} {path} -> {code} (expected {status}): {out}")
        return out


class Failed(Exception):
    pass


def wait_for(what: str, timeout: float, probe: Any, every: float = 2.0) -> Any:
    """Poll ``probe()`` until it returns something truthy."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            value = probe()
        except (OSError, urllib.error.URLError):
            value = None  # the API is not up yet
        if value:
            return value
        if time.monotonic() > deadline:
            raise Failed(f"timed out after {timeout:.0f} s waiting for {what}")
        time.sleep(every)


def run(
    api: Api, gateway: Api, timeout: float, simulator: bool, user: str | None
) -> None:
    start = time.monotonic()

    def step(text: str) -> None:
        print(f"[{time.monotonic() - start:5.0f} s] ok  {text}", flush=True)

    def healthy() -> Any:
        code, body = api.call("GET", "/health")
        return body if code == 200 and body.get("model_version") else None

    health = wait_for("/health with a loaded model", timeout, healthy)
    step(f"health: db {health['db']}, model {health['model_version']}")

    if user:
        api.ok("GET", "/machines", status=401)
        api.sign_in(user, os.environ["SMOKE_PASSWORD"])
        gateway.headers["Authorization"] = f"Bearer {os.environ['SIMULATOR_TOKEN']}"
        step(f"sign-in: anonymous refused, signed in as {user}")

    machines = {m["code"]: m for m in api.ok("GET", "/machines")}
    if len(machines) != 6:
        raise Failed(f"expected the 6 seeded machines, got {sorted(machines)}")
    techs = api.ok("GET", "/technicians")
    actions = api.ok("GET", "/actions")
    step(
        f"seed: {len(machines)} machines, {len(techs)} technicians, "
        f"{len(actions)} actions"
    )

    models = api.ok("GET", "/models")
    api.ok("GET", "/analytics/dataset")
    step(
        f"reports: winner {models['winner']['name']}, threshold "
        f"{models['threshold']['value']}"
    )

    if simulator:

        def all_reporting() -> bool:
            ms = api.ok("GET", "/machines")
            return all(m["latest_reading"] for m in ms if m["status"] != "offline")

        wait_for("readings from the simulator", timeout, all_reporting)
        step("simulator: every machine sends readings")

    # A gateway reporting a lasting failure: ingest -> prediction -> engine.
    # A single reading is not enough: the signal must be confirmed.
    gw = machines[GATEWAY_MACHINE]
    for _ in range(GATEWAY_ATTEMPTS):
        body = gateway.ok("POST", f"/machines/{gw['id']}/readings", HDF_READING, 201)
        if body["recommendations"]:
            break
    pred, recos = body["prediction"], body["recommendations"]
    if not recos or not all(r["rationale"] and r["factors"] for r in recos):
        raise Failed(f"a failure reading gave no explained recommendation: {body}")
    step(
        f"ingest: p {pred['failure_probability']:.2f} -> "
        f"{recos[0]['priority']} {recos[0]['action_code']}"
    )
    api.ok("POST", f"/recommendations/{recos[0]['id']}/reject", {"note": "smoke test"})
    step("reject: the gateway recommendation is rejected")

    what_if = dict(HDF_READING, quality_variant="M")
    what_if.pop("source")
    api.ok("POST", "/predict", what_if)
    step("what-if: POST /predict")

    if simulator:
        # Demo step 2: a fault scenario -> the model -> a recommendation.
        sc = machines[SCENARIO_MACHINE]
        api.ok("PATCH", f"/machines/{sc['id']}", {"sim_scenario": SCENARIO})

        def proposed() -> Any:
            rs = api.ok(
                "GET", f"/recommendations?machine_id={sc['id']}&status=proposed"
            )
            return next((r for r in rs if r["is_primary"]), None)

        reco = wait_for(f"a recommendation for {SCENARIO_MACHINE}", timeout, proposed)
        step(
            f"scenario {SCENARIO} on {SCENARIO_MACHINE}: {reco['priority']} "
            f"{reco['action_code']}"
        )
    else:
        sc, reco = gw, None
        body = gateway.ok("POST", f"/machines/{gw['id']}/readings", HDF_READING, 201)
        reco = body["recommendations"][0]

    # Demo step 4: accept -> work order -> complete -> the machine is ok.
    wo = api.ok(
        "POST",
        f"/recommendations/{reco['id']}/accept",
        {"technician_id": techs[0]["id"], "note": "smoke test"},
    )
    if wo["status"] != "planned":
        raise Failed(f"a work order with a technician should be planned: {wo}")
    api.ok("PATCH", f"/work-orders/{wo['id']}", {"status": "in_progress"})
    done = api.ok(
        "POST",
        f"/work-orders/{wo['id']}/complete",
        {"actual_cost_eur": 50, "notes": "smoke test"},
    )
    if done["status"] != "done":
        raise Failed(f"work order not done: {done}")
    machine = api.ok("GET", f"/machines/{sc['id']}")
    if machine["status"] != "ok" or machine["sim_scenario"] != "normal":
        raise Failed(f"machine not back to ok/normal: {machine}")
    step(f"work order {wo['id']} done, {sc['code']} is ok again")

    kpis = api.ok("GET", "/analytics/fleet")
    step(f"fleet KPIs: {kpis['machine_counts_by_status']}")
    print(f"PASSED in {time.monotonic() - start:.0f} s")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--api", default="http://localhost:8000/api/v1")
    p.add_argument(
        "--timeout",
        type=float,
        default=180,
        help="seconds to wait for each asynchronous step",
    )
    p.add_argument(
        "--no-simulator",
        action="store_true",
        help="the stack runs without the simulator",
    )
    p.add_argument("--user", help="sign in as this user (SMOKE_PASSWORD)")
    args = p.parse_args()
    try:
        run(
            Api(args.api),
            Api(args.api),
            args.timeout,
            simulator=not args.no_simulator,
            user=args.user,
        )
    except Failed as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
