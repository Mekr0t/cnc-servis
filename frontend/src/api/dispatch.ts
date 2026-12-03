import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, getJson, patchJson, postJson } from './client';
import { FLEET_REFRESH_MS } from './fleet';
import { isDispatchRecommendation, isDispatchWorkOrder, isTechnician, type Decision, type OrderChange } from './dispatch-contract';
import {
  acceptSampleRecommendation, completeSampleOrder, rejectSampleRecommendation,
  sampleOrders, sampleRecommendations, sampleTechnicians, updateSampleOrder,
} from './dispatch-mock';

const polling = { refetchInterval: FLEET_REFRESH_MS, staleTime: FLEET_REFRESH_MS, retry: 1 };

function readList<Item>(value: unknown, check: (item: unknown) => item is Item): Item[] {
  if (!Array.isArray(value) || !value.every(check)) throw new Error('The API returned an invalid dispatcher response.');
  return value;
}

export function useDispatchRecommendations(priority: string, status: string) {
  return useQuery({
    ...polling, queryKey: ['dispatch', 'recommendations', priority, status],
    queryFn: async ({ signal }) => {
      if (__MOCK_API__) return sampleRecommendations(priority, status);
      const params = new URLSearchParams();
      if (priority) params.set('priority', priority);
      if (status) params.set('status', status);
      const payload = await getJson(`/recommendations${params.size ? `?${params}` : ''}`, signal);
      return readList(payload, isDispatchRecommendation);
    },
  });
}

export function useDispatchOrders() {
  return useQuery({
    ...polling, queryKey: ['dispatch', 'work-orders'],
    queryFn: async ({ signal }) => __MOCK_API__ ? sampleOrders()
      : readList(await getJson('/work-orders', signal), isDispatchWorkOrder),
  });
}

export function useTechnicians(enabled: boolean) {
  return useQuery({
    queryKey: ['technicians'], enabled, staleTime: 60_000, retry: 1,
    queryFn: async ({ signal }) => __MOCK_API__ ? sampleTechnicians
      : readList(await getJson('/technicians', signal), isTechnician),
  });
}

function useDispatchRefresh() {
  const client = useQueryClient();
  return () => {
    void client.invalidateQueries({ queryKey: ['dispatch'] }, { cancelRefetch: true });
    void client.invalidateQueries({ queryKey: ['fleet'], exact: true });
    void client.invalidateQueries({ queryKey: ['machine'] });
  };
}

export function useRecommendationDecision() {
  const refresh = useDispatchRefresh();
  return useMutation({
    mutationFn: async (command: Decision) => {
      if (command.kind === 'reject') {
        if (__MOCK_API__) rejectSampleRecommendation(command.id, command.input.note);
        else await postJson(`/recommendations/${command.id}/reject`, command.input);
        return { kind: 'reject' } as const;
      }
      const payload = __MOCK_API__ ? acceptSampleRecommendation(command.id, command.input)
        : await postJson(`/recommendations/${command.id}/accept`, command.input);
      // The order was created even if the server responds without a work-order representation.
      const nested = typeof payload === 'object' && payload !== null && 'work_order' in payload ? payload.work_order : payload;
      const orderId = typeof nested === 'object' && nested !== null && 'id' in nested
        && typeof nested.id === 'number' && Number.isSafeInteger(nested.id) && nested.id > 0 ? nested.id : undefined;
      return { kind: 'accept', orderId } as const;
    },
    onSuccess: refresh,
    onError: (error) => { if (error instanceof ApiError && error.status === 409) refresh(); },
  });
}

export function useWorkOrderChange() {
  const refresh = useDispatchRefresh();
  return useMutation({
    mutationFn: async (command: OrderChange) => {
      if (command.kind === 'complete') {
        if (__MOCK_API__) completeSampleOrder(command.id, command.input);
        else await postJson(`/work-orders/${command.id}/complete`, command.input);
      } else if (__MOCK_API__) updateSampleOrder(command.id, command.input);
      else await patchJson(`/work-orders/${command.id}`, command.input);
      return command.kind;
    },
    onSuccess: refresh,
    onError: (error) => { if (error instanceof ApiError && error.status === 409) refresh(); },
  });
}
