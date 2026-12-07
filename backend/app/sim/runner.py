"""Fleet simulator: an external REST client, like an IoT gateway (SPEC §6).

``python -m app.sim.runner``. Every ``SIM_TICK_SECONDS`` it posts one reading per
machine to ``POST /machines/{id}/readings``; every ``SIM_REFRESH_CYCLES`` cycles
it reads ``GET /machines`` to follow ``sim_scenario``, ``quality_variant`` and
``tool_change_seq`` (a completed TOOL_REPLACE resets the simulated tool wear).
A scenario fades in gradually; going back to ``normal`` recovers at once, because
completing a work order sets it (the fault was fixed).
It never touches the DB. The telemetry itself comes from ``generator.py``.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

import httpx
import numpy as np
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.sim import generator

logger = logging.getLogger("app.sim.runner")

# The values of a reading the ingest accepts (SPEC §3, ReadingIn).
READING_KEYS = (
    "air_temp_k",
    "process_temp_k",
    "rotational_speed_rpm",
    "torque_nm",
    "tool_wear_min",
    "source",
)
# Which mode a simulated failure reports when several rules fire at once.
FAILURE_ORDER = ("PWF", "OSF", "HDF", "TWF")
MAX_BACKOFF_SECONDS = 30.0


class SimSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", hide_input_in_errors=True)

    api_url: str = "http://localhost:8000/api/v1"
    simulator_token: str = ""  # the same as in the API (SPEC §3, sign-in)
    sim_enabled: bool = True
    sim_tick_seconds: float = 5.0
    sim_wear_scale: float = 0.2
    sim_failures: bool = False
    # A simulated failure needs a non-normal scenario whose AI4I failure rule
    # held for this many consecutive cycles (time for the dispatcher to act).
    sim_failure_after_cycles: int = 24
    # GET /machines every N cycles: a scenario change applies within N ticks.
    sim_refresh_cycles: int = 1
    sim_seed: int | None = None


@dataclass
class SimMachine:
    id: int
    code: str
    variant: str
    scenario: str
    tool_change_seq: int
    offline: bool
    state: generator.MachineState
    twf_limit_min: int
    rule_streak: int = 0  # consecutive cycles in which a failure rule held


@dataclass
class Fleet:
    """The simulated state of every machine. No I/O: the loop feeds it."""

    rng: np.random.Generator
    wear_scale: float = 0.2
    machines: dict[int, SimMachine] = field(default_factory=dict)

    def sync(self, api_machines: Iterable[Mapping[str, Any]]) -> None:
        """Follow the machines as the API reports them (GET /machines)."""
        seen = set()
        for m in api_machines:
            seen.add(m["id"])
            sim = self.machines.get(m["id"])
            if sim is None:
                self.machines[m["id"]] = SimMachine(
                    id=m["id"],
                    code=m["code"],
                    variant=m["quality_variant"],
                    scenario=m["sim_scenario"],
                    tool_change_seq=m["tool_change_seq"],
                    offline=m["status"] == "offline",
                    state=generator.initial_state(m["quality_variant"], self.rng),
                    twf_limit_min=generator.draw_twf_limit(self.rng),
                )
                continue
            if m["tool_change_seq"] > sim.tool_change_seq:
                logger.info("%s: tool changed, wear reset", sim.code)
                sim.state = generator.reset_tool(sim.state)
                sim.twf_limit_min = generator.draw_twf_limit(self.rng)
            if m["sim_scenario"] != sim.scenario:
                if m["sim_scenario"] == "normal":
                    # Back to normal = the fault was fixed (a completed work
                    # order sets it): recover at once instead of fading out.
                    sim.state = recovered(sim.state)
                logger.info(
                    "%s: scenario %s -> %s", sim.code, sim.scenario, m["sim_scenario"]
                )
            sim.tool_change_seq = m["tool_change_seq"]
            sim.scenario = m["sim_scenario"]
            sim.variant = m["quality_variant"]
            sim.offline = m["status"] == "offline"
        for gone in set(self.machines) - seen:
            del self.machines[gone]

    def tick(self) -> list[tuple[SimMachine, dict[str, Any]]]:
        """One cycle: the next reading of every running machine.

        An offline machine (simulated failure) is stopped and sends nothing
        until its corrective work order is completed.
        """
        out = []
        for sim in self.machines.values():
            if sim.offline:
                continue
            sim.state, reading = generator.step(
                sim.state,
                sim.scenario,
                sim.variant,
                self.rng,
                wear_scale=self.wear_scale,
            )
            out.append((sim, reading))
        return out


def recovered(state: generator.MachineState) -> generator.MachineState:
    """The state without any scenario effect (all intensities zero)."""
    return replace(state, intensity=(0.0,) * len(generator.BLENDED_SCENARIOS))


def failure_mode(sim: SimMachine, reading: Mapping[str, Any]) -> str | None:
    """The AI4I rule that the reading breaks, if any (simulated failures)."""
    modes = generator.failure_modes(reading, sim.twf_limit_min)
    return next((m for m in FAILURE_ORDER if m in modes), None)


def due_failure(
    sim: SimMachine, reading: Mapping[str, Any], after_cycles: int
) -> str | None:
    """The failure to simulate now, if any.

    In normal operation the AI4I rules hit about 3 % of the readings, which
    would stop the fleet every few seconds. A failure therefore needs an active
    scenario whose rule held for ``after_cycles`` consecutive cycles: the story
    "an ignored alert ends in a breakdown".
    """
    mode = failure_mode(sim, reading) if sim.scenario != "normal" else None
    sim.rule_streak = sim.rule_streak + 1 if mode else 0
    return mode if sim.rule_streak >= after_cycles else None


class Runner:
    def __init__(
        self,
        settings: SimSettings,
        client: httpx.Client,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.settings = settings
        self.client = client
        self.sleep = sleep
        self.clock = clock
        self.fleet = Fleet(
            np.random.default_rng(settings.sim_seed), settings.sim_wear_scale
        )
        self.cycle = 0
        self._events_supported = True

    def refresh(self) -> bool:
        """GET /machines; False when the API is not reachable."""
        try:
            r = self.client.get("/machines", params={"limit": 1000})
            r.raise_for_status()
        except httpx.HTTPError as exc:
            logger.warning("GET /machines failed: %s", exc)
            return False
        self.fleet.sync(r.json())
        return True

    def post_reading(self, sim: SimMachine, reading: Mapping[str, Any]) -> None:
        body = {k: reading[k] for k in READING_KEYS}
        try:
            r = self.client.post(f"/machines/{sim.id}/readings", json=body)
        except httpx.HTTPError as exc:
            logger.warning("%s: reading not sent: %s", sim.code, exc)
            return
        if r.status_code != 201:
            logger.warning(
                "%s: reading rejected (%s): %s", sim.code, r.status_code, r.text
            )

    def post_failure(self, sim: SimMachine, mode: str) -> None:
        if not self._events_supported:
            return
        try:
            r = self.client.post(f"/machines/{sim.id}/events", json={"mode": mode})
        except httpx.HTTPError as exc:
            logger.warning("%s: failure event not sent: %s", sim.code, exc)
            return
        if r.status_code == 501:
            logger.warning("simulated failures are not implemented in the API yet")
            self._events_supported = False
        elif r.status_code == 201:
            logger.info("%s: simulated %s failure", sim.code, mode)
            sim.offline = True

    def run_cycle(self) -> bool:
        """One cycle; False when the machines could not be refreshed."""
        due = self.cycle % self.settings.sim_refresh_cycles == 0
        if (due or not self.fleet.machines) and not self.refresh():
            return False
        for sim, reading in self.fleet.tick():
            self.post_reading(sim, reading)
            if self.settings.sim_failures:
                after = self.settings.sim_failure_after_cycles
                mode = due_failure(sim, reading, after)
                if mode is not None:
                    sim.rule_streak = 0
                    self.post_failure(sim, mode)
        self.cycle += 1
        return True

    def run(self, cycles: int | None = None) -> None:
        """Run ``cycles`` cycles (forever without it), one per tick."""
        tick = self.settings.sim_tick_seconds
        backoff = tick
        done = 0
        while cycles is None or done < cycles:
            start = self.clock()
            if self.run_cycle():
                backoff = tick
                self.sleep(max(0.0, tick - (self.clock() - start)))
            else:
                logger.info("API not reachable, retrying in %.0f s", backoff)
                self.sleep(backoff)
                backoff = min(backoff * 2, MAX_BACKOFF_SECONDS)
            done += 1


def auth_headers(settings: SimSettings) -> dict[str, str]:
    token = settings.simulator_token
    return {"Authorization": f"Bearer {token}"} if token else {}


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request
    settings = SimSettings()
    if not settings.sim_enabled:
        logger.info("simulator disabled (SIM_ENABLED=false), idling")
        while True:
            time.sleep(3600)
    logger.info(
        "simulator: %s every %.0f s, wear scale %.2f, failures %s",
        settings.api_url,
        settings.sim_tick_seconds,
        settings.sim_wear_scale,
        settings.sim_failures,
    )
    with httpx.Client(
        base_url=settings.api_url, timeout=10.0, headers=auth_headers(settings)
    ) as client:
        Runner(settings, client).run()


if __name__ == "__main__":
    main()
