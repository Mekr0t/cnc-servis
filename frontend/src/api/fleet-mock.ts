import { sampleAvoidedLoss, sampleDispatchMachine } from './dispatch-mock';
import type { FleetSnapshot, Machine } from './fleet';
import { sampleMachineFields, samplePredictionBrief } from './sample-machine-fields';

type SeedMachine = Machine & { expectedLoss?: number };

const baseMachines: SeedMachine[] = [
  { ...sampleMachineFields(5), status: 'critical',
    latest_prediction: samplePredictionBrief(0.91), expectedLoss: 447,
    primary_recommendation: { id: 51, action_code: 'LOAD_REDUCE', action_name: 'Reduce load', priority: 'P1' } },
  { ...sampleMachineFields(4), status: 'maintenance',
    latest_prediction: samplePredictionBrief(0.32), primary_recommendation: null },
  { ...sampleMachineFields(1), status: 'ok',
    latest_prediction: samplePredictionBrief(0.12), primary_recommendation: null },
  { ...sampleMachineFields(2), status: 'ok',
    latest_prediction: samplePredictionBrief(0.09), primary_recommendation: null },
  { ...sampleMachineFields(6), status: 'ok',
    latest_prediction: null, primary_recommendation: null },
];

const phases = [
  { status: 'ok', probability: 0.12, recommendation: null },
  { status: 'warning', probability: 0.72, recommendation: { id: 31, action_code: 'SPEED_ADJUST', action_name: 'Adjust spindle speed', priority: 'P2' } },
  { status: 'critical', probability: 0.86, recommendation: { id: 33, action_code: 'COOLING_SERVICE', action_name: 'Inspect the cooling system', priority: 'P1' } },
] as const;

const demoStartedAt = performance.now();

export function getMockFleet(): FleetSnapshot {
  const phase = phases[Math.floor((performance.now() - demoStartedAt) / 5_000) % phases.length];
  const seeds: SeedMachine[] = [
    ...baseMachines,
    {
      ...sampleMachineFields(3), status: phase.status,
      latest_prediction: samplePredictionBrief(phase.probability),
      primary_recommendation: phase.recommendation, expectedLoss: 973,
    },
  ];
  const byStatus: FleetSnapshot['metrics']['machine_counts_by_status'] = {
    ok: 0, attention: 0, warning: 0, critical: 0, maintenance: 0, offline: 0,
  };
  const byPriority: FleetSnapshot['metrics']['open_recommendations_by_priority'] = {
    P1: 0, P2: 0, P3: 0, P4: 0,
  };
  let expectedLossEur = 0;
  const machines = seeds.map(({ expectedLoss, ...seed }) => {
    const dispatch = sampleDispatchMachine(seed.id);
    if (dispatch) {
      const { risk, priorities, ...snapshot } = dispatch;
      expectedLossEur += risk;
      byStatus[snapshot.status] += 1;
      for (const priority of priorities) byPriority[priority] += 1;
      return { ...seed, ...snapshot };
    }
    byStatus[seed.status] += 1;
    if (seed.primary_recommendation) {
      byPriority[seed.primary_recommendation.priority] += 1;
      expectedLossEur += expectedLoss ?? 0;
    }
    return seed;
  });
  return {
    machines,
    metrics: {
      machine_counts_by_status: byStatus,
      open_recommendations_by_priority: byPriority,
      expected_loss_eur: expectedLossEur,
      avoided_loss_eur: 740 + sampleAvoidedLoss(),
    },
  };
}
