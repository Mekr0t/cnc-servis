import { useQuery } from '@tanstack/react-query';
import { isActionList } from '@/lib/actions-format';
import { sampleActions } from './actions-mock';
import { getJson } from './client';

export function useActionCatalog() {
  return useQuery({
    queryKey: ['actions'],
    queryFn: async ({ signal }) => {
      const payload: unknown = __MOCK_API__ ? sampleActions : await getJson('/actions', signal);
      if (!isActionList(payload)) throw new Error('The API returned an invalid action catalog.');
      return payload;
    },
    staleTime: 300_000,
    retry: false,
  });
}
