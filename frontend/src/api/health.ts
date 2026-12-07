import { useQuery } from '@tanstack/react-query';
import { getJson } from './client';
import type { paths } from './schema';

type Health = paths['/api/v1/health']['get']['responses'][200]['content']['application/json'];

const mockHealth: Health = { status: 'ok', db: true, model_version: null };

function isHealth(value: unknown): value is Health {
  return typeof value === 'object' && value !== null
    && 'status' in value && value.status === 'ok'
    && 'db' in value && typeof value.db === 'boolean'
    && 'model_version' in value
    && (value.model_version === null || typeof value.model_version === 'string');
}

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: async ({ signal }) => {
      if (__MOCK_API__) return mockHealth;

      const health = await getJson('/health', signal);
      if (!isHealth(health)) throw new Error('The API returned an invalid health response.');
      return health;
    },
    retry: 1,
    staleTime: 30_000,
  });
}
