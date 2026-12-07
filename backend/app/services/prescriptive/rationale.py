"""One-sentence English rationale templates (SPEC §5.4). Pure string building."""

from __future__ import annotations


def _lead(p: float, threshold: float, mode: str | None, risk_eur: float) -> str:
    cause = f"most likely {mode}" if mode else "the failure mode is unknown"
    return (
        f"Failure probability {p:.0%} (threshold {threshold:.0%}), {cause}; "
        f"expected loss without intervention is €{risk_eur:,.0f}"
    )


def _tail(priority: str, deadline_h: float) -> str:
    return f"priority {priority}, within {deadline_h:g} h."


def action_rationale(
    *,
    action_name: str,
    p: float,
    threshold: float,
    mode: str | None,
    risk_eur: float,
    cost_eur: float,
    downtime_h: float,
    net_benefit_eur: float,
    priority: str,
    deadline_h: float,
) -> str:
    """A regular candidate: probability, mode, loss, action, cost, benefit, deadline."""
    return (
        f"{_lead(p, threshold, mode, risk_eur)}; {action_name.lower()} costs "
        f"€{cost_eur:,.0f} with {downtime_h:g} h of downtime and saves a net "
        f"€{net_benefit_eur:,.0f}, {_tail(priority, deadline_h)}"
    )


def tool_life_rationale(
    *,
    action_name: str,
    wear_min: int,
    remaining_min: int,
    limit_min: int,
    cost_eur: float,
    priority: str,
    deadline_h: float,
) -> str:
    """The tool-life rule (ADR 0003): the model barely sees TWF."""
    return (
        f"The tool has run for {wear_min} min, {remaining_min} min remain until "
        f"the {limit_min} min limit; {action_name.lower()} (€{cost_eur:,.0f}) is "
        f"recommended by the tool-life rule, {_tail(priority, deadline_h)}"
    )


def fallback_rationale(
    *,
    action_name: str,
    p: float,
    threshold: float,
    mode: str | None,
    risk_eur: float,
    priority: str,
    deadline_h: float,
) -> str:
    """Nothing pays off: monitor and inspect."""
    why = (
        "no action pays off for it"
        if mode
        else "the cause is unknown, so an inspection is needed"
    )
    return (
        f"{_lead(p, threshold, mode, risk_eur)}, but {why}; "
        f"{action_name.lower()} is recommended, {_tail(priority, deadline_h)}"
    )
