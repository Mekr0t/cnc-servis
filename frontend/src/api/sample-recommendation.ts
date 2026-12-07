import type { components } from './schema';

type Preview = components['schemas']['WhatIfRecommendation'];
type Recommendation = components['schemas']['RecommendationOut'];
type Factors = Preview['factors'];
type Action = Pick<Preview, 'action_code' | 'action_name' | 'priority' | 'rationale'>;
type Cost = Pick<Preview, 'risk_eur' | 'action_cost_eur' | 'net_benefit_eur'>;
type Context = Omit<Factors, keyof Cost>;

export function samplePreview(action: Action, cost: Cost, context: Context, isPrimary = true): Preview {
  return {
    ...action, ...cost, is_primary: isPrimary, factors: { ...cost, ...context },
    deadline_at: new Date(Date.now() + context.deadline_hours * 3_600_000).toISOString(),
  };
}

export function sampleRecommendation(
  preview: Preview,
  id: number,
  machineId: number,
  predictionId: number,
  timestamp: string,
): Recommendation {
  return {
    ...preview, id, machine_id: machineId, prediction_id: predictionId,
    machine_code: `CNC-${String(machineId).padStart(2, '0')}`, status: 'proposed',
    decided_at: null, decision_note: null, created_at: timestamp, updated_at: timestamp,
  };
}
