import { skipToken, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, getJson, patchJson } from './client';
import { FLEET_REFRESH_MS } from './fleet';
import {
  isDetail, isPrediction, isReading, isRecommendation, isWorkOrder,
  type MachineDetail, type Scenario,
} from './machine-detail-contract';
import {
  changeSampleScenario, getSampleMachine, getSampleRecommendations, getSampleTelemetry, getSampleWorkOrders,
} from './machine-detail-mock';

export const MACHINE_HISTORY_LIMIT = 200;

const polling = { refetchInterval: FLEET_REFRESH_MS, staleTime: FLEET_REFRESH_MS, retry: 1 };

const isNotFound = (error: unknown) => error instanceof ApiError && error.status === 404;

const detailKey = (id: number | null) => ['machine', id] as const;
const telemetryKey = (id: number) => [...detailKey(id), 'telemetry'] as const;
const recommendationKey = (id: number) => [...detailKey(id), 'recommendations'] as const;

function readDetail(payload: unknown, id: number): MachineDetail {
  if (!isDetail(payload) || payload.id !== id) throw new Error('The API returned an invalid machine.');
  return payload;
}

function readList<Row>(payload: unknown, check: (row: unknown) => row is Row): Row[] {
  if (!Array.isArray(payload) || !payload.every(check)) throw new Error('The API returned invalid machine data.');
  return payload;
}

function mostRecent<Row extends { ts: string }>(rows: Row[]): Row[] {
  return rows.sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts)).slice(-MACHINE_HISTORY_LIMIT);
}

export function useMachine(id: number | null, { poll = true }: { poll?: boolean } = {}) {
  return useQuery({
    ...polling, queryKey: detailKey(id), staleTime: poll ? FLEET_REFRESH_MS : 60_000,
    queryFn: id === null ? skipToken : async ({ signal }) => __MOCK_API__ ? getSampleMachine(id)
      : readDetail(await getJson(`/machines/${id}`, signal), id),
    retry: (count, error) => count < 1 && !isNotFound(error),
    refetchInterval: (query) => poll && !isNotFound(query.state.error) ? FLEET_REFRESH_MS : false,
  });
}

export function useMachineTelemetry(id: number) {
  return useQuery({
    ...polling, queryKey: telemetryKey(id),
    queryFn: async ({ signal }) => {
      if (__MOCK_API__) return getSampleTelemetry(id, MACHINE_HISTORY_LIMIT);
      const query = `limit=${MACHINE_HISTORY_LIMIT}`;
      const [readings, predictions] = await Promise.all([
        getJson(`/machines/${id}/readings?${query}`, signal),
        getJson(`/machines/${id}/predictions?${query}`, signal),
      ]);
      return {
        readings: mostRecent(readList(readings, isReading)),
        predictions: mostRecent(readList(predictions, isPrediction)),
      };
    },
  });
}

export function useMachineLatestReading(id: number) {
  return useQuery({
    ...polling, queryKey: [...telemetryKey(id), 'latest-reading'],
    queryFn: async ({ signal }) => {
      if (__MOCK_API__) return getSampleTelemetry(id, 1).readings.at(-1) ?? null;
      const readings = readList(await getJson(`/machines/${id}/readings?limit=1`, signal), isReading);
      return mostRecent(readings).at(-1) ?? null;
    },
  });
}

export function useMachineRecommendations(id: number) {
  return useQuery({
    ...polling, queryKey: recommendationKey(id),
    queryFn: async ({ signal }) => __MOCK_API__ ? getSampleRecommendations(id)
      : readList(await getJson(`/recommendations?machine_id=${id}`, signal), isRecommendation)
        .filter((row) => row.machine_id === id),
  });
}

export function useMachineWorkOrders(id: number) {
  return useQuery({
    ...polling, queryKey: [...detailKey(id), 'work-orders'],
    queryFn: async ({ signal }) => __MOCK_API__ ? getSampleWorkOrders(id)
      : readList(await getJson(`/work-orders?machine_id=${id}`, signal), isWorkOrder)
        .filter((row) => row.machine_id === id),
  });
}

export function useMachineScenario(id: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (scenario: Scenario) => __MOCK_API__ ? changeSampleScenario(id, scenario)
      : readDetail(await patchJson(`/machines/${id}`, { sim_scenario: scenario }), id),
    onSuccess: async (machine) => {
      await queryClient.cancelQueries({ queryKey: detailKey(id), exact: true });
      queryClient.setQueryData(detailKey(id), machine);
      void queryClient.invalidateQueries({ queryKey: telemetryKey(id) });
      void queryClient.invalidateQueries({ queryKey: recommendationKey(id) });
      void queryClient.invalidateQueries({ queryKey: ['fleet'], exact: true });
    },
  });
}
