"""Seed values (SPEC §2 "Seed", §5.2, §5.3). Data only, no logic.

The action catalog is SPEC §5.2. Customers, machines and technicians are
fictional demo data. The domain expert owns the values (DOM-02): change them
here and in SPEC together; the prescriptive tests (SPEC §5.6) must still pass.

Applicability keys (``applicability`` of an action, read by the engine):

- ``priority``: the action qualifies only at this priority (e.g. ``"P1"``)
- ``tool_wear_min_gte``: the reading's tool wear is at least this many minutes
- ``torque_nm_gte``: the reading's torque is at least this many Nm
- ``fallback``: ``"true"`` = never a regular candidate, only the fallback when
  nothing else qualifies (SPEC §5.4, step 5)

An empty dict means "always applicable".
"""

from __future__ import annotations

from datetime import date
from typing import Any

ALL_MODES = ("TWF", "HDF", "PWF", "OSF")

# Downtime cost per hour by criticality (SPEC §5.3), stored on each machine.
HOURLY_DOWNTIME_COST_EUR = {"A": 250.0, "B": 150.0, "C": 80.0}

ACTIONS: list[dict[str, Any]] = [
    {
        "code": "EMERGENCY_STOP",
        "name": "Immediate stop and service intervention",
        "action_type": "immediate",
        "description": "Stop the machine now and send a technician to find and "
        "remove the cause before the failure happens.",
        "parts_cost_eur": 0,
        "labor_hours": 3,
        "downtime_hours": 3,
        "productivity_loss_hours": 0,
        "effectiveness": dict.fromkeys(ALL_MODES, 0.99),
        "applicability": {"priority": "P1"},
    },
    {
        "code": "TOOL_REPLACE",
        "name": "Tool (milling cutter) replacement",
        "action_type": "preventive",
        "description": "Replace the worn milling cutter with a new one.",
        "parts_cost_eur": 120,
        "labor_hours": 0.5,
        "downtime_hours": 0.5,
        "productivity_loss_hours": 0,
        "effectiveness": {"TWF": 0.95, "OSF": 0.80},
        "applicability": {"tool_wear_min_gte": 60},
    },
    {
        "code": "COOLING_SERVICE",
        "name": "Cooling service (cleaning, fan, coolant)",
        "action_type": "preventive",
        "description": "Clean the heat exchanger, check the fan and top up or "
        "replace the coolant.",
        "parts_cost_eur": 90,
        "labor_hours": 1.5,
        "downtime_hours": 1.5,
        "productivity_loss_hours": 0,
        "effectiveness": {"HDF": 0.90},
        "applicability": {},
    },
    {
        "code": "DRIVE_INSPECTION",
        "name": "Spindle drive and wiring diagnostics",
        "action_type": "preventive",
        "description": "Diagnose the spindle drive, the power supply and the "
        "wiring; fix loose or damaged parts.",
        "parts_cost_eur": 150,
        "labor_hours": 2,
        "downtime_hours": 2,
        "productivity_loss_hours": 0,
        "effectiveness": {"PWF": 0.85},
        "applicability": {},
    },
    {
        "code": "SPEED_ADJUST",
        "name": "Adjust spindle speed to the safe range",
        "action_type": "parameter",
        "description": "Change the spindle speed of the running program so that "
        "heat dissipation and power stay in the safe range.",
        "parts_cost_eur": 0,
        "labor_hours": 0.1,
        "downtime_hours": 0,
        "productivity_loss_hours": 0.2,
        "effectiveness": {"HDF": 0.60, "PWF": 0.50},
        "applicability": {},
    },
    {
        "code": "LOAD_REDUCE",
        "name": "Reduce load (feed, depth of cut)",
        "action_type": "parameter",
        "description": "Lower the feed rate or the depth of cut to reduce the "
        "torque on the tool.",
        "parts_cost_eur": 0,
        "labor_hours": 0.1,
        "downtime_hours": 0,
        "productivity_loss_hours": 0.5,
        "effectiveness": {"OSF": 0.70, "PWF": 0.50},
        "applicability": {"torque_nm_gte": 45},
    },
    {
        "code": "JOB_RESCHEDULE",
        "name": "Move a demanding job to another machine",
        "action_type": "planning",
        "description": "Move the next demanding job to a machine with a fresher "
        "tool and run lighter jobs here until the next tool change.",
        "parts_cost_eur": 50,
        "labor_hours": 0,
        "downtime_hours": 0,
        "productivity_loss_hours": 0.3,
        "effectiveness": {"OSF": 0.60, "PWF": 0.40},
        "applicability": {"tool_wear_min_gte": 100},
    },
    {
        "code": "MONITOR",
        "name": "Increased monitoring and a check at the next downtime",
        "action_type": "monitoring",
        "description": "Watch the machine more closely and inspect it at the next "
        "planned downtime.",
        "parts_cost_eur": 10,
        "labor_hours": 0.2,
        "downtime_hours": 0,
        "productivity_loss_hours": 0,
        "effectiveness": {},
        "applicability": {"fallback": "true"},
    },
]

# Fictional companies; e-mails use the reserved example.com domain.
CUSTOMERS: list[dict[str, Any]] = [
    {
        "name": "Hornad Precision Parts s.r.o.",
        "ico": "50000001",
        "contact_email": "maintenance@hornad-parts.example.com",
        "contact_phone": "+421 900 000 101",
        "address": "Priemyselna 1, 040 01 Kosice",
    },
    {
        "name": "Torysa Components a.s.",
        "ico": "50000002",
        "contact_email": "service@torysa.example.com",
        "contact_phone": "+421 900 000 102",
        "address": "Strojarska 12, 080 01 Presov",
    },
    {
        "name": "Ondava Machining s.r.o.",
        "ico": "50000003",
        "contact_email": "plant@ondava-machining.example.com",
        "contact_phone": None,
        "address": "Dielenska 5, 093 01 Vranov nad Toplou",
    },
]

# customer = index into CUSTOMERS. A mix of criticality A/B/C and variants L/M/H.
MACHINES: list[dict[str, Any]] = [
    {
        "code": "CNC-01",
        "name": "Vertical machining center 1",
        "model": "VMC 850",
        "customer": 0,
        "criticality": "A",
        "quality_variant": "H",
        "installed_at": date(2021, 3, 15),
    },
    {
        "code": "CNC-02",
        "name": "Vertical machining center 2",
        "model": "VMC 850",
        "customer": 0,
        "criticality": "B",
        "quality_variant": "M",
        "installed_at": date(2021, 3, 15),
    },
    {
        "code": "CNC-03",
        "name": "5-axis machining center",
        "model": "5AX 650",
        "customer": 1,
        "criticality": "A",
        "quality_variant": "M",
        "installed_at": date(2022, 9, 1),
    },
    {
        "code": "CNC-04",
        "name": "Horizontal machining center",
        "model": "HMC 500",
        "customer": 1,
        "criticality": "B",
        "quality_variant": "L",
        "installed_at": date(2019, 11, 20),
    },
    {
        "code": "CNC-05",
        "name": "Compact milling machine 1",
        "model": "CM 400",
        "customer": 2,
        "criticality": "C",
        "quality_variant": "L",
        "installed_at": date(2018, 5, 7),
    },
    {
        "code": "CNC-06",
        "name": "Compact milling machine 2",
        "model": "CM 400",
        "customer": 2,
        "criticality": "C",
        "quality_variant": "H",
        "installed_at": date(2023, 2, 13),
    },
]

TECHNICIANS: list[dict[str, Any]] = [
    {
        "name": "Peter Hudak",
        "specialization": "mechanical (tools, spindle)",
        "email": "peter.hudak@cnc-servis.example.com",
    },
    {
        "name": "Jana Kollarova",
        "specialization": "electrical (drives, wiring)",
        "email": "jana.kollarova@cnc-servis.example.com",
    },
    {
        "name": "Marek Ondrus",
        "specialization": "cooling and hydraulics",
        "email": "marek.ondrus@cnc-servis.example.com",
    },
]
