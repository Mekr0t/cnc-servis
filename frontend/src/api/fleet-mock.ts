import type { FleetSnapshot, Machine } from './fleet';

const baseMachines: Machine[] = [
  { id: 5, code: 'CNC-05', customer_name: 'Orion Toolworks', status: 'critical',
    latest_prediction: { failure_probability: 0.91 },
    primary_recommendation: { action_name: 'Reduce load', priority: 'P1' } },
  { id: 4, code: 'CNC-04', customer_name: 'Orion Toolworks', status: 'maintenance',
    latest_prediction: { failure_probability: 0.32 }, primary_recommendation: null },
  { id: 1, code: 'CNC-01', customer_name: 'Northline Parts', status: 'ok',
    latest_prediction: { failure_probability: 0.12 }, primary_recommendation: null },
  { id: 2, code: 'CNC-02', customer_name: 'Northline Parts', status: 'ok',
    latest_prediction: { failure_probability: 0.09 }, primary_recommendation: null },
  { id: 6, code: 'CNC-06', customer_name: 'Orion Toolworks', status: 'ok',
    latest_prediction: null, primary_recommendation: null },
];

const phases = [
  { status: 'ok', probability: 0.12, recommendation: null },
  { status: 'warning', probability: 0.72, recommendation: { action_name: 'Adjust spindle speed', priority: 'P2' } },
  { status: 'critical', probability: 0.86, recommendation: { action_name: 'Inspect the cooling system', priority: 'P1' } },
] as const;

const demoStartedAt = performance.now();

export function getMockFleet(): FleetSnapshot {
  const phase = phases[Math.floor((performance.now() - demoStartedAt) / 5_000) % phases.length];
  const machines: Machine[] = [
    ...baseMachines,
    {
      id: 3, code: 'CNC-03', customer_name: 'Northline Parts', status: phase.status,
      latest_prediction: { failure_probability: phase.probability },
      primary_recommendation: phase.recommendation,
    },
  ];
  const byStatus: FleetSnapshot['metrics']['machine_counts_by_status'] = {
    ok: 0, attention: 0, warning: 0, critical: 0, maintenance: 0, offline: 0,
  };
  const byPriority: FleetSnapshot['metrics']['open_recommendations_by_priority'] = {
    P1: 0, P2: 0, P3: 0, P4: 0,
  };
  for (const machine of machines) {
    byStatus[machine.status] += 1;
    if (machine.primary_recommendation) byPriority[machine.primary_recommendation.priority] += 1;
  }
  return {
    machines,
    metrics: {
      machine_counts_by_status: byStatus,
      open_recommendations_by_priority: byPriority,
      risk_eur: 447 + (phase.recommendation ? 973 : 0),
      avoided_loss_eur: 740,
    },
  };
}
