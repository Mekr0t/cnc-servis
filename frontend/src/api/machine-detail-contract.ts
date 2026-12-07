import type { components } from './schema';
import type { components as secured } from './secured-schema';

export type MachineDetail = components['schemas']['MachineDetail']
  & Partial<Pick<secured['schemas']['MachineRecord'], 'archived_at'>>;
export type Scenario = MachineDetail['sim_scenario'];
export type Reading = components['schemas']['MachineReading'];
export type Prediction = components['schemas']['MachinePrediction'];
export type Recommendation = components['schemas']['RecommendationOut'];
export type WorkOrder = components['schemas']['WorkOrderOut'];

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
    && (value.archived_at == null || timestamp(value.archived_at))
    && isScenario(value.sim_scenario)
    && (value.tool_change_seq === undefined || (finite(value.tool_change_seq)
      && Number.isSafeInteger(value.tool_change_seq) && value.tool_change_seq >= 0));
}

export function isReading(value: unknown): value is Reading {
  return record(value) && timestamp(value.ts)
    && finite(value.air_temp_k) && finite(value.process_temp_k) && finite(value.torque_nm)
    && Number.isSafeInteger(value.rotational_speed_rpm) && Number.isSafeInteger(value.tool_wear_min);
}

function isFactor(value: unknown): boolean {
  return record(value) && typeof value.feature === 'string'
    && finite(value.value) && finite(value.contribution);
}

export function isPrediction(value: unknown): value is Prediction {
  return record(value) && timestamp(value.ts) && fraction(value.failure_probability)
    && fraction(value.threshold) && typeof value.is_failure_predicted === 'boolean' && record(value.mode_probabilities)
    && Object.values(value.mode_probabilities).every(fraction)
    && (value.top_factors == null || (Array.isArray(value.top_factors) && value.top_factors.every(isFactor)));
}

function hasAction(value: Record<string, unknown>): boolean {
  return (value.action_name === undefined || typeof value.action_name === 'string')
    && (value.action_code === undefined || typeof value.action_code === 'string')
    && Boolean(value.action_name || value.action_code);
}

export function isRecommendation(value: unknown): value is Recommendation {
  return record(value) && id(value.id) && id(value.machine_id) && hasAction(value)
    && typeof value.is_primary === 'boolean' && oneOf(value.priority, priorities) && typeof value.rationale === 'string'
    && oneOf(value.status, ['proposed', 'accepted', 'rejected', 'expired', 'done']);
}

export function isWorkOrder(value: unknown): value is WorkOrder {
  return record(value) && id(value.id) && id(value.machine_id) && hasAction(value)
    && oneOf(value.priority, priorities)
    && oneOf(value.status, ['new', 'planned', 'in_progress', 'done', 'cancelled'])
    && (value.technician_name == null || typeof value.technician_name === 'string')
    && (value.technician_id == null || id(value.technician_id))
    && (value.planned_for === null || timestamp(value.planned_for))
    && (value.completed_at === null || timestamp(value.completed_at));
}
