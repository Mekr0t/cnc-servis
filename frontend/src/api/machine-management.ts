import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, patchJson, postJson } from './client';
import type { components } from './secured-schema';

type Customer = components['schemas']['Customer'];
type ArchivedMachine = components['schemas']['ArchivedMachine'];
export type MachineInput = components['schemas']['MachineInput'];

function isCustomer(value: unknown): value is Customer {
  return value !== null && typeof value === 'object'
    && 'id' in value && typeof value.id === 'number' && Number.isSafeInteger(value.id)
    && 'name' in value && typeof value.name === 'string';
}

function isArchived(value: unknown): value is ArchivedMachine {
  return isCustomer(value) && 'code' in value && typeof value.code === 'string'
    && 'archived_at' in value && typeof value.archived_at === 'string';
}

export function useCustomers() {
  return useQuery({
    queryKey: ['customers'],
    queryFn: async ({ signal }) => {
      const value = await getJson('/customers', signal);
      if (!Array.isArray(value) || !value.every(isCustomer)) throw new Error('Invalid customer list.');
      return value;
    },
  });
}

export function useArchivedMachines() {
  return useQuery({
    queryKey: ['archived-machines'],
    queryFn: async ({ signal }) => {
      const value = await getJson('/machines/archived', signal);
      if (!Array.isArray(value) || !value.every(isArchived)) throw new Error('Invalid archived machine list.');
      return value;
    },
  });
}

export function useMachineRecord() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (change: { id?: number; input: MachineInput } | { id: number; archive: true }) => {
      if ('archive' in change) await postJson(`/machines/${change.id}/archive`, {});
      else if (change.id === undefined) await postJson('/machines', change.input);
      else await patchJson(`/machines/${change.id}/record`, change.input);
    },
    onSuccess: async (_result, change) => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ['fleet'] }),
        client.invalidateQueries({ queryKey: ['archived-machines'] }),
        'archive' in change ? client.invalidateQueries({ queryKey: ['dispatch'] }) : undefined,
        change.id === undefined ? undefined : client.invalidateQueries({ queryKey: ['machine', change.id] }),
      ]);
    },
  });
}
