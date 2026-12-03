import type { components } from './schema';
import { isRecommendation, isWorkOrder } from './machine-detail-contract';

type Models = components['schemas'];

export type DispatchRecommendation = Models['DispatchRecommendation'];
export type DispatchWorkOrder = Models['DispatchWorkOrder'];
export type Technician = Models['DispatchTechnician'];
export type AcceptInput = Models['AcceptRecommendation'];
export type UpdateOrder = Models['UpdateWorkOrder'];
export type CompleteInput = Models['CompleteWorkOrder'];
export type Decision =
  | { kind: 'accept'; id: number; input: AcceptInput }
  | { kind: 'reject'; id: number; input: Models['RejectRecommendation'] };
export type OrderChange =
  | { kind: 'update'; id: number; input: UpdateOrder }
  | { kind: 'complete'; id: number; input: CompleteInput };

export const priorityLabels = { P1: 'P1', P2: 'P2', P3: 'P3', P4: 'P4' } satisfies Record<DispatchRecommendation['priority'], string>;

export const recommendationStatuses = {
  proposed: 'Proposed', accepted: 'Accepted', rejected: 'Rejected', expired: 'Expired', done: 'Done',
} satisfies Record<DispatchRecommendation['status'], string>;

export const editableOrderStatuses = {
  new: 'New', planned: 'Planned', in_progress: 'In progress', cancelled: 'Cancelled',
} satisfies Record<NonNullable<UpdateOrder['status']>, string>;

export const orderStatuses = { ...editableOrderStatuses, done: 'Done' } satisfies Record<DispatchWorkOrder['status'], string>;

export function isEditableOrderStatus(value: string): value is NonNullable<UpdateOrder['status']> {
  return Object.hasOwn(editableOrderStatuses, value);
}

function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function validId(value: unknown): boolean {
  return finite(value) && Number.isSafeInteger(value) && value > 0;
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function optionalText(value: unknown): boolean {
  return value == null || typeof value === 'string';
}

export function isDispatchRecommendation(value: unknown): value is DispatchRecommendation {
  if (!record(value)) return false;
  const { risk_eur, action_cost_eur, net_benefit_eur, deadline_at, machine_code, decision_note, factors } = value;
  return isRecommendation(value) && finite(risk_eur) && finite(action_cost_eur) && finite(net_benefit_eur)
    && (deadline_at === null || (typeof deadline_at === 'string' && Number.isFinite(Date.parse(deadline_at))))
    && (machine_code === undefined || typeof machine_code === 'string')
    && optionalText(decision_note)
    && (factors === undefined || (record(factors)
      && (factors.downtime_hours === undefined || finite(factors.downtime_hours))
      && (factors.criticality === undefined || factors.criticality === 'A' || factors.criticality === 'B' || factors.criticality === 'C')));
}

export function isDispatchWorkOrder(value: unknown): value is DispatchWorkOrder {
  if (!record(value)) return false;
  const { technician_id, recommendation_id, machine_code, notes, actual_cost_eur } = value;
  return isWorkOrder(value) && (technician_id === null || validId(technician_id))
    && (recommendation_id == null || validId(recommendation_id))
    && (machine_code === undefined || typeof machine_code === 'string')
    && optionalText(notes)
    && (actual_cost_eur == null || (finite(actual_cost_eur) && actual_cost_eur >= 0));
}

export function isTechnician(value: unknown): value is Technician {
  return record(value) && validId(value.id) && typeof value.name === 'string';
}
