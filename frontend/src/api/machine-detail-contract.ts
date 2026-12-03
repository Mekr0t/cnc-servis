import type { components } from './schema';

export type MachineDetail = components['schemas']['MachineDetail'];
export type Scenario = MachineDetail['sim_scenario'];
export type Reading = components['schemas']['MachineReading'];
export type Prediction = components['schemas']['MachinePrediction'];
export type Recommendation = components['schemas']['MachineRecommendation'];
export type WorkOrder = components['schemas']['MachineWorkOrder'];

export const scenarioLabels = {
  normal: 'Normal', overheat: 'Overheat', overload: 'Overload', power: 'Power', wear: 'Tool wear',
} satisfies Record<Scenario, string>;

const machineStatuses = ['ok', 'attention', 'warning', 'critical', 'maintenance', 'offline'];
const priorities = ['P1', 'P2', 'P3', 'P4'];

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function id(value: unknown): boolean {
  return finite(value) && Number.isSafeInteger(value) && value > 0;
}

function oneOf(value: unknown, values: readonly string[]): boolean {
  return typeof value === 'string' && values.includes(value);
}

export function isScenario(value: unknown): value is Scenario {
  return oneOf(value, Object.keys(scenarioLabels));
}

function timestamp(value: unknown): boolean {
  return typeof value === 'string' && Number.isFinite(Date.parse(value));
}

function fraction(value: unknown): boolean {
  return finite(value) && value >= 0 && value <= 1;
}

export function isDetail(value: unknown): value is MachineDetail {
  return record(value) && id(value.id) && typeof value.code === 'string'
    && typeof value.customer_name === 'string' && oneOf(value.status, machineStatuses)
    && isScenario(value.sim_scenario);
}

export function isReading(value: unknown): value is Reading {
  return record(value) && timestamp(value.ts)
    && ['air_temp_k', 'process_temp_k', 'rotational_speed_rpm', 'torque_nm', 'tool_wear_min']
      .every((key) => finite(value[key]));
}

function isFactor(value: unknown): boolean {
  return record(value) && typeof value.feature === 'string'
    && finite(value.value) && finite(value.contribution);
}

export function isPrediction(value: unknown): value is Prediction {
  return record(value) && timestamp(value.ts) && fraction(value.failure_probability)
    && fraction(value.threshold) && record(value.mode_probabilities)
    && Object.values(value.mode_probabilities).every(fraction)
    && (value.top_factors == null || (Array.isArray(value.top_factors) && value.top_factors.every(isFactor)));
}

export function isRecommendation(value: unknown): value is Recommendation {
  return record(value) && id(value.id) && id(value.machine_id) && typeof value.action_name === 'string'
    && oneOf(value.priority, priorities) && typeof value.rationale === 'string'
    && oneOf(value.status, ['proposed', 'accepted', 'rejected', 'expired', 'done']);
}

export function isWorkOrder(value: unknown): value is WorkOrder {
  return record(value) && id(value.id) && id(value.machine_id) && typeof value.action_name === 'string'
    && oneOf(value.priority, priorities)
    && oneOf(value.status, ['new', 'planned', 'in_progress', 'done', 'cancelled'])
    && (value.technician_name === null || typeof value.technician_name === 'string')
    && (value.planned_for === null || timestamp(value.planned_for))
    && (value.completed_at === null || timestamp(value.completed_at));
}
