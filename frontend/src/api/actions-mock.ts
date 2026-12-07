import type { ActionOut } from '@/lib/actions-format';

const all = { TWF: 0.99, HDF: 0.99, PWF: 0.99, OSF: 0.99 };

/** Sample mode fixture; mirrors backend/app/seed/data.py. */
export const sampleActions: ActionOut[] = [
  { code: 'EMERGENCY_STOP', name: 'Immediate stop and service intervention', action_type: 'immediate',
    description: 'Stop the machine now and send a technician to find and remove the cause before the failure happens.',
    parts_cost_eur: 0, labor_hours: 3, downtime_hours: 3, productivity_loss_hours: 0,
    effectiveness: all, applicability: { priority: 'P1' }, active: true },
  { code: 'TOOL_REPLACE', name: 'Tool (milling cutter) replacement', action_type: 'preventive',
    description: 'Replace the worn milling cutter with a new one.',
    parts_cost_eur: 120, labor_hours: 0.5, downtime_hours: 0.5, productivity_loss_hours: 0,
    effectiveness: { TWF: 0.95, OSF: 0.8 }, applicability: { tool_wear_min_gte: 60 }, active: true },
  { code: 'COOLING_SERVICE', name: 'Cooling service (cleaning, fan, coolant)', action_type: 'preventive',
    description: 'Clean the heat exchanger, check the fan and top up or replace the coolant.',
    parts_cost_eur: 90, labor_hours: 1.5, downtime_hours: 1.5, productivity_loss_hours: 0,
    effectiveness: { HDF: 0.9 }, applicability: {}, active: true },
  { code: 'DRIVE_INSPECTION', name: 'Spindle drive and wiring diagnostics', action_type: 'preventive',
    description: 'Diagnose the spindle drive, the power supply and the wiring; fix loose or damaged parts.',
    parts_cost_eur: 150, labor_hours: 2, downtime_hours: 2, productivity_loss_hours: 0,
    effectiveness: { PWF: 0.85 }, applicability: {}, active: true },
  { code: 'SPEED_ADJUST', name: 'Adjust spindle speed to the safe range', action_type: 'parameter',
    description: 'Change the spindle speed of the running program so that heat dissipation and power stay in the safe range.',
    parts_cost_eur: 0, labor_hours: 0.1, downtime_hours: 0, productivity_loss_hours: 0.2,
    effectiveness: { HDF: 0.6, PWF: 0.5 }, applicability: {}, active: true },
  { code: 'LOAD_REDUCE', name: 'Reduce load (feed, depth of cut)', action_type: 'parameter',
    description: 'Lower the feed rate or the depth of cut to reduce the torque on the tool.',
    parts_cost_eur: 0, labor_hours: 0.1, downtime_hours: 0, productivity_loss_hours: 0.5,
    effectiveness: { OSF: 0.7, PWF: 0.5 }, applicability: { torque_nm_gte: 45 }, active: true },
  { code: 'JOB_RESCHEDULE', name: 'Move a demanding job to another machine', action_type: 'planning',
    description: 'Move the next demanding job to a machine with a fresher tool and run lighter jobs here until the next tool change.',
    parts_cost_eur: 50, labor_hours: 0, downtime_hours: 0, productivity_loss_hours: 0.3,
    effectiveness: { OSF: 0.6, PWF: 0.4 }, applicability: { tool_wear_min_gte: 100 }, active: true },
  { code: 'MONITOR', name: 'Increased monitoring and a check at the next downtime', action_type: 'monitoring',
    description: 'Watch the machine more closely and inspect it at the next planned downtime.',
    parts_cost_eur: 10, labor_hours: 0.2, downtime_hours: 0, productivity_loss_hours: 0,
    effectiveness: {}, applicability: { fallback: 'true' }, active: true },
];
