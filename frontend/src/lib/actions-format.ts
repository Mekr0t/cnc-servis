import type { components } from '@/api/schema';

export type ActionOut = components['schemas']['ActionOut'];

const typeLabels: Record<string, string> = {
  immediate: 'Immediate', preventive: 'Preventive', parameter: 'Parameter change', planning: 'Planning', monitoring: 'Monitoring',
};
const actionTypeOrder = ['immediate', 'preventive', 'parameter', 'planning', 'monitoring'];

export const actionTypeLabel = (type: string): string => typeLabels[type] ?? type;
export const actionTypeRank = (type: string): number => {
  const index = actionTypeOrder.indexOf(type);
  return index === -1 ? actionTypeOrder.length : index;
};

const modeOrder = ['TWF', 'HDF', 'PWF', 'OSF'];

/** "HDF 90 %" style entries in a fixed mode order; unknown modes go last. */
export function effectivenessEntries(effectiveness: Record<string, number>): string[] {
  const rank = (mode: string) => { const i = modeOrder.indexOf(mode); return i === -1 ? modeOrder.length : i; };
  return Object.entries(effectiveness)
    .sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b))
    .map(([mode, value]) => `${mode} ${Math.round(value * 100)} %`);
}

/** Plain-English applicability; empty mapping means always applicable. */
export function applicabilityText(applicability: Record<string, number | string>): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(applicability)) {
    if (key === 'priority') parts.push(`only at ${String(value)}`);
    else if (key === 'tool_wear_min_gte') parts.push(`tool wear ≥ ${String(value)} min`);
    else if (key === 'torque_nm_gte') parts.push(`torque ≥ ${String(value)} Nm`);
    else if (key === 'fallback') { if (String(value) === 'true') parts.push('fallback when nothing else pays off'); }
    else parts.push(`${key.replaceAll('_', ' ')}: ${String(value)}`);
  }
  return parts.length ? parts.join(', ') : 'always';
}

export function isFallback(action: Pick<ActionOut, 'applicability'>): boolean {
  return String(action.applicability.fallback) === 'true';
}

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
const nonNegative = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && value >= 0;

function isAction(value: unknown): value is ActionOut {
  if (!record(value)) return false;
  const { effectiveness, applicability } = value;
  return typeof value.code === 'string' && typeof value.name === 'string' && typeof value.description === 'string'
    && typeof value.action_type === 'string' && typeof value.active === 'boolean'
    && nonNegative(value.parts_cost_eur) && nonNegative(value.labor_hours)
    && nonNegative(value.downtime_hours) && nonNegative(value.productivity_loss_hours)
    && record(effectiveness) && Object.values(effectiveness).every(nonNegative)
    && record(applicability) && Object.values(applicability).every((v) => typeof v === 'string' || typeof v === 'number');
}

export function isActionList(value: unknown): value is ActionOut[] {
  return Array.isArray(value) && value.every(isAction);
}
