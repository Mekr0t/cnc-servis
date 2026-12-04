import { ApiError } from './client';
import type {
  AcceptInput, CompleteInput, DispatchRecommendation, DispatchWorkOrder, Technician, UpdateOrder,
} from './dispatch-contract';
import type { Machine } from './fleet';

const now = Date.now();
const atHours = (hours: number) => new Date(now + hours * 3_600_000).toISOString();

export const sampleTechnicians: readonly Technician[] = [
  { id: 1, name: 'Technician A' },
  { id: 2, name: 'Technician B' },
  { id: 3, name: 'Technician C' },
];

const recommendations = new Map<number, DispatchRecommendation>([
  [51, { id: 51, machine_id: 5, machine_code: 'CNC-05', action_name: 'Reduce load', priority: 'P1', status: 'proposed',
    rationale: 'High torque and accumulated tool wear increase strain. Reduce the load to lower the expected loss.',
    risk_eur: 447, action_cost_eur: 45, net_benefit_eur: 250, deadline_at: atHours(1),
    factors: { criticality: 'A', downtime_hours: 0 } }],
  [31, { id: 31, machine_id: 3, machine_code: 'CNC-03', action_name: 'Adjust spindle speed', priority: 'P2',
    status: 'proposed', rationale: 'Low speed and a small temperature difference reduce cooling.',
    risk_eur: 973, action_cost_eur: 35, net_benefit_eur: 496, deadline_at: atHours(8),
    factors: { criticality: 'B', downtime_hours: 0 } }],
  [32, { id: 32, machine_id: 3, machine_code: 'CNC-03', action_name: 'Service the cooling system', priority: 'P2',
    status: 'proposed', rationale: 'Inspect the cooling system if the temperature difference stays low.',
    risk_eur: 973, action_cost_eur: 382.5, net_benefit_eur: 351.9, deadline_at: atHours(8),
    factors: { criticality: 'B', downtime_hours: 1.5 } }],
]);

const sampleActionsWithDowntime = new Set(['Replace the tool']);
const workOrders = new Map<number, DispatchWorkOrder>([
  [17, { id: 17, machine_id: 3, machine_code: 'CNC-03', action_name: 'Inspect the cooling system',
    priority: 'P2', status: 'done', planned_for: atHours(-24), completed_at: atHours(-23),
    technician_id: 1, technician_name: 'Technician A', recommendation_id: null }],
  [18, { id: 18, machine_id: 4, machine_code: 'CNC-04', action_code: 'TOOL_REPLACE', action_name: 'Replace the tool',
    priority: 'P2', status: 'in_progress', planned_for: atHours(-1), completed_at: null,
    technician_id: 2, technician_name: 'Technician B', recommendation_id: null }],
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
    status: input.planned_for ? 'planned' : 'new', priority: rec.priority, technician_id,
    technician_name: technicianName(technician_id), planned_for: input.planned_for ?? null,
    completed_at: null, recommendation_id: rec.id,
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
  workOrders.set(id, { ...original, ...input, technician_id, technician_name: technicianName(technician_id) });
  touched.add(original.machine_id);
}

export function completeSampleOrder(id: number, input: CompleteInput): void {
  const order = getOpenOrder(id);
  if (order.status !== 'in_progress') throw new ApiError(409);
  if (input.actual_cost_eur !== undefined && (!Number.isFinite(input.actual_cost_eur) || input.actual_cost_eur < 0)) {
    throw new ApiError(422);
  }
  const time = Date.now();
  const rec = order.recommendation_id == null ? undefined : recommendations.get(order.recommendation_id);
  workOrders.set(id, { ...order, status: 'done', completed_at: new Date(time).toISOString(),
    notes: input.notes, actual_cost_eur: input.actual_cost_eur });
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
  const lead = open[0];
  const downtime = sampleOrders(id).some((order) => {
    if (order.status !== 'in_progress') return false;
    const rec = order.recommendation_id == null ? undefined : recommendations.get(order.recommendation_id);
    return sampleActionsWithDowntime.has(order.action_name ?? '') || (rec?.factors?.downtime_hours ?? 0) > 0;
  });
  const severity = { P1: 'critical', P2: 'warning', P3: 'attention', P4: 'ok' } as const;
  const status: Machine['status'] = downtime ? 'maintenance' : lead ? severity[lead.priority] : 'ok';
  const failure_probability = lead ? ({ P1: 0.91, P2: 0.72, P3: 0.38, P4: 0.12 })[lead.priority] : 0.12;
  return {
    status,
    latest_prediction: { failure_probability },
    primary_recommendation: lead ? { action_name: lead.action_name || lead.action_code || 'Maintenance', priority: lead.priority } : null,
    risk: open.reduce((total, item) => total + item.risk_eur, 0),
    priorities: open.map((item) => item.priority),
  };
}

export function sampleAvoidedLoss(): number {
  return sampleRecommendations('', 'done').reduce((total, item) => total + item.net_benefit_eur, 0);
}
