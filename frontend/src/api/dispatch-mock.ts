import { ApiError } from './client';
import type {
  AcceptInput, CompleteInput, DispatchRecommendation, DispatchWorkOrder, Technician, UpdateOrder,
} from './dispatch-contract';
import type { Machine } from './fleet';
import { samplePredictionBrief } from './sample-machine-fields';
import { samplePreview, sampleRecommendation } from './sample-recommendation';

const now = Date.now();
const atHours = (hours: number) => new Date(now + hours * 3_600_000).toISOString();

export const sampleTechnicians: readonly Technician[] = [
  { id: 1, name: 'Technician A', specialization: 'Mechanical', email: 'a@example.test', active: true },
  { id: 2, name: 'Technician B', specialization: 'Electrical', email: 'b@example.test', active: true },
  { id: 3, name: 'Technician C', specialization: 'Maintenance', email: 'c@example.test', active: true },
];

const dispatchSuggestions = [
  sampleRecommendation(samplePreview(
    { action_code: 'LOAD_REDUCE', action_name: 'Reduce load', priority: 'P1',
      rationale: 'High torque and accumulated tool wear increase strain. Reduce the load to lower the expected loss.' },
    { risk_eur: 447, action_cost_eur: 45, net_benefit_eur: 250 },
    { p_failure: 0.91, most_likely_mode: 'OSF', criticality: 'A', downtime_hours: 0,
      hourly_downtime_cost_eur: 250, deadline_hours: 1 },
  ), 51, 5, 5, atHours(0)),
  sampleRecommendation(samplePreview(
    { action_code: 'SPEED_ADJUST', action_name: 'Adjust spindle speed', priority: 'P2',
      rationale: 'Low speed and a small temperature difference reduce cooling.' },
    { risk_eur: 973, action_cost_eur: 35, net_benefit_eur: 496 },
    { p_failure: 0.72, most_likely_mode: 'HDF', criticality: 'B', downtime_hours: 0,
      hourly_downtime_cost_eur: 150, deadline_hours: 8 },
  ), 31, 3, 3, atHours(0)),
  sampleRecommendation(samplePreview(
    { action_code: 'COOLING_SERVICE', action_name: 'Service the cooling system', priority: 'P2',
      rationale: 'Inspect the cooling system if the temperature difference stays low.' },
    { risk_eur: 973, action_cost_eur: 382.5, net_benefit_eur: 351.9 },
    { p_failure: 0.72, most_likely_mode: 'HDF', criticality: 'B', downtime_hours: 1.5,
      hourly_downtime_cost_eur: 150, deadline_hours: 8 }, false,
  ), 32, 3, 3, atHours(0)),
];
const recommendations = new Map(dispatchSuggestions.map((item) => [item.id, item]));

const sampleActionsWithDowntime = new Set(['TOOL_REPLACE', 'COOLING_SERVICE']);
const workOrders = new Map<number, DispatchWorkOrder>([
  [17, { id: 17, machine_id: 3, machine_code: 'CNC-03', action_code: 'COOLING_SERVICE', action_name: 'Inspect the cooling system', kind: 'inspection',
    priority: 'P2', status: 'done', planned_for: atHours(-24), completed_at: atHours(-23),
    technician_id: 1, technician_name: 'Technician A', recommendation_id: null,
    started_at: atHours(-24), actual_cost_eur: null, notes: null, created_at: atHours(-25) }],
  [18, { id: 18, machine_id: 4, machine_code: 'CNC-04', action_code: 'TOOL_REPLACE', action_name: 'Replace the tool', kind: 'preventive',
    priority: 'P2', status: 'in_progress', planned_for: atHours(-1), completed_at: null,
    technician_id: 2, technician_name: 'Technician B', recommendation_id: null,
    started_at: atHours(-1), actual_cost_eur: null, notes: null, created_at: atHours(-2) }],
]);

const touched = new Set<number>();
const completed = new Map<number, number>();
const toolChanges = new Map<number, number[]>();
let nextOrder = 19;

function getProposed(id: number): DispatchRecommendation {
  const item = recommendations.get(id);
  if (!item) throw new ApiError(404);
  if (item.status !== 'proposed') throw new ApiError(409);
  return item;
}

function getOpenOrder(id: number): DispatchWorkOrder {
  const order = workOrders.get(id);
  if (!order) throw new ApiError(404);
  if (order.status === 'done' || order.status === 'cancelled') throw new ApiError(409);
  return order;
}

function technicianName(id: number | null): string | null {
  if (id === null) return null;
  const technician = sampleTechnicians.find((item) => item.id === id);
  if (!technician) throw new ApiError(422);
  return technician.name;
}

export function sampleRecommendations(priority = '', status = ''): DispatchRecommendation[] {
  return [...recommendations.values()].filter((item) => (!priority || item.priority === priority)
    && (!status || item.status === status));
}

export function sampleOrders(machineId?: number): DispatchWorkOrder[] {
  return [...workOrders.values()].filter((item) => machineId === undefined || item.machine_id === machineId);
}

export function acceptSampleRecommendation(id: number, input: AcceptInput): DispatchWorkOrder {
  const rec = getProposed(id);
  const technician_id = input.technician_id ?? null;
  const order: DispatchWorkOrder = {
    id: nextOrder, machine_id: rec.machine_id, machine_code: rec.machine_code,
    action_name: rec.action_name, action_code: rec.action_code,
    kind: rec.action_code === 'COOLING_SERVICE' ? 'preventive' : 'parameter_change',
    status: technician_id !== null || input.planned_for ? 'planned' : 'new', priority: rec.priority, technician_id,
    technician_name: technicianName(technician_id), planned_for: input.planned_for ?? null,
    started_at: null, completed_at: null, recommendation_id: rec.id,
    actual_cost_eur: null, notes: null, created_at: new Date().toISOString(),
  };
  nextOrder += 1;
  workOrders.set(order.id, order);
  recommendations.set(id, { ...rec, status: 'accepted', decision_note: input.note?.trim() || null });
  touched.add(rec.machine_id);
  return order;
}

export function rejectSampleRecommendation(id: number, note: string): void {
  const rec = getProposed(id);
  const decision_note = note.trim();
  if (!decision_note) throw new ApiError(422);
  recommendations.set(id, { ...rec, status: 'rejected', decision_note });
  touched.add(rec.machine_id);
}

export function updateSampleOrder(id: number, input: UpdateOrder): void {
  const original = getOpenOrder(id);
  const technician_id = input.technician_id === undefined ? original.technician_id : input.technician_id;
  const status = input.status ?? original.status;
  const started_at = status === 'in_progress' && original.started_at === null ? new Date().toISOString() : original.started_at;
  workOrders.set(id, {
    ...original, ...input, status, started_at, technician_id, technician_name: technicianName(technician_id),
  });
  touched.add(original.machine_id);
}

export function completeSampleOrder(id: number, input: CompleteInput): void {
  const order = getOpenOrder(id);
  if (order.status !== 'in_progress') throw new ApiError(409);
  if (input.actual_cost_eur != null && (!Number.isFinite(input.actual_cost_eur) || input.actual_cost_eur < 0)) {
    throw new ApiError(422);
  }
  const time = Date.now();
  const rec = order.recommendation_id == null ? undefined : recommendations.get(order.recommendation_id);
  workOrders.set(id, { ...order, status: 'done', completed_at: new Date(time).toISOString(),
    notes: input.notes ?? null, actual_cost_eur: input.actual_cost_eur ?? null });
  if (rec) recommendations.set(rec.id, { ...rec, status: 'done' });
  completed.set(order.machine_id, time);
  if (order.action_code === 'TOOL_REPLACE') {
    toolChanges.set(order.machine_id, [...sampleToolChanges(order.machine_id), time]);
  }
  touched.add(order.machine_id);
}

export function sampleToolChanges(machineId: number): readonly number[] {
  return toolChanges.get(machineId) ?? [];
}

export function sampleCompletionTime(machineId: number) {
  return completed.get(machineId);
}

export function sampleDispatchMachine(id: number) {
  if (!touched.has(id)) return undefined;
  const open = sampleRecommendations().filter((rec) => rec.machine_id === id
    && (rec.status === 'proposed' || rec.status === 'accepted')).sort((a, b) => a.priority.localeCompare(b.priority));
  const lead = open.find((item) => item.is_primary);
  const downtime = sampleOrders(id).some((order) => {
    if (order.status !== 'in_progress') return false;
    const rec = order.recommendation_id == null ? undefined : recommendations.get(order.recommendation_id);
    return sampleActionsWithDowntime.has(order.action_code) || (rec?.factors?.downtime_hours ?? 0) > 0;
  });
  const severity = { P1: 'critical', P2: 'warning', P3: 'attention', P4: 'ok' } as const;
  const status: Machine['status'] = downtime ? 'maintenance' : lead ? severity[lead.priority] : 'ok';
  const failure_probability = lead ? ({ P1: 0.91, P2: 0.72, P3: 0.38, P4: 0.12 })[lead.priority] : 0.12;
  return {
    status,
    latest_prediction: samplePredictionBrief(failure_probability),
    primary_recommendation: lead ? {
      id: lead.id, action_code: lead.action_code, action_name: lead.action_name, priority: lead.priority,
    } : null,
    risk: lead?.risk_eur ?? 0,
    priorities: open.map((item) => item.priority),
  };
}

export function sampleAvoidedLoss(): number {
  return sampleRecommendations('', 'done').reduce((total, item) => total + item.net_benefit_eur, 0);
}
