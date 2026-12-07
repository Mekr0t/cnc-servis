import { sampleAvoidedLoss } from './dispatch-mock';
import type { FleetSnapshot } from './fleet';
import { getSampleMachineSnapshot } from './machine-detail-mock';

export function getMockFleet(): FleetSnapshot {
  const byStatus: FleetSnapshot['metrics']['machine_counts_by_status'] = {
    ok: 0, attention: 0, warning: 0, critical: 0, maintenance: 0, offline: 0,
  };
  const byPriority: FleetSnapshot['metrics']['open_recommendations_by_priority'] = {
    P1: 0, P2: 0, P3: 0, P4: 0,
  };
  const now = Date.now();
  let expectedLossEur = 0;
  const machines = Array.from({ length: 6 }, (_, index) => {
    const { machine, open, risk } = getSampleMachineSnapshot(index + 1, now);
    byStatus[machine.status] += 1;
    for (const recommendation of open) byPriority[recommendation.priority] += 1;
    expectedLossEur += risk;
    return machine;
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
