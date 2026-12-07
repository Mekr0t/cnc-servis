import type { components } from './schema';

type Machine = components['schemas']['MachineSummary'];
type PredictionBrief = components['schemas']['PredictionBrief'];

export const SAMPLE_THRESHOLD = 0.30;

export function sampleMachineFields(id: number) {
  const code = `CNC-${String(id).padStart(2, '0')}`;
  return {
    id, code, name: code, customer_name: id <= 3 ? 'Northline Parts' : 'Orion Toolworks',
    criticality: id === 5 ? 'A' : 'B', quality_variant: 'M', sim_scenario: 'normal',
    tool_change_seq: 0, latest_reading: null,
  } satisfies Partial<Machine>;
}

export function samplePredictionBrief(failure_probability: number): PredictionBrief {
  return {
    failure_probability, is_failure_predicted: failure_probability >= SAMPLE_THRESHOLD,
    ts: new Date().toISOString(),
  };
}
