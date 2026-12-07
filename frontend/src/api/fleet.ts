import { useQuery } from '@tanstack/react-query';
import { getMockFleet } from './fleet-mock';
import { getJson } from './client';
import type { paths } from './schema';

type FleetMetrics = paths['/api/v1/analytics/fleet']['get']['responses'][200]['content']['application/json'];
export type Machine = paths['/api/v1/machines']['get']['responses'][200]['content']['application/json'][number];
export type FleetSnapshot = { metrics: FleetMetrics; machines: Machine[] };

export const FLEET_REFRESH_MS = 5_000;

export const machineStatusOrder = [
  'critical', 'offline', 'warning', 'attention', 'maintenance', 'ok',
] as const satisfies readonly Machine['status'][];

export const statusLabels = {
  ok: 'OK',
  attention: 'Attention',
  warning: 'Warning',
  critical: 'Critical',
  maintenance: 'Maintenance',
  offline: 'Offline',
} satisfies Record<Machine['status'], string>;

const priorities = ['P1', 'P2', 'P3', 'P4'] as const;

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0;
}

function isAmount(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function isProbability(value: unknown): value is number {
  return isAmount(value) && value >= 0 && value <= 1;
}

function isMetrics(value: unknown): value is FleetMetrics {
  if (!isRecord(value)) return false;
  const { machine_counts_by_status, open_recommendations_by_priority, expected_loss_eur, avoided_loss_eur } = value;
  return isRecord(machine_counts_by_status)
    && machineStatusOrder.every((status) => isCount(machine_counts_by_status[status]))
    && isRecord(open_recommendations_by_priority)
    && priorities.every((priority) => isCount(open_recommendations_by_priority[priority]))
    && isAmount(expected_loss_eur)
    && isAmount(avoided_loss_eur);
}

function isMachine(value: unknown): value is Machine {
  if (!isRecord(value)) return false;
  const { id, code, customer_name, status, latest_prediction, primary_recommendation } = value;
  return isCount(id) && id > 0
    && typeof code === 'string'
    && typeof customer_name === 'string'
    && machineStatusOrder.some((candidate) => status === candidate)
    && (latest_prediction === null
      || (isRecord(latest_prediction) && isProbability(latest_prediction.failure_probability)))
    && (primary_recommendation === null
      || (isRecord(primary_recommendation)
        && typeof primary_recommendation.action_name === 'string'
        && priorities.some((priority) => primary_recommendation.priority === priority)));
}

async function fetchFleet(signal: AbortSignal): Promise<FleetSnapshot> {
  if (__MOCK_API__) return getMockFleet();

  const [metrics, machines] = await Promise.all([
    getJson('/analytics/fleet', signal),
    getJson('/machines', signal),
  ]);
  if (!isMetrics(metrics) || !Array.isArray(machines) || !machines.every(isMachine)) {
    throw new Error('The API returned an invalid fleet response.');
  }
  return { metrics, machines };
}

export function useFleet() {
  return useQuery({
    queryKey: ['fleet'],
    queryFn: ({ signal }) => fetchFleet(signal),
    refetchInterval: FLEET_REFRESH_MS,
    staleTime: FLEET_REFRESH_MS,
    retry: 1,
  });
}
