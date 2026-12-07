import { queryOptions, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { ApiError, getJson, postJson, setSessionToken } from './client';
import type { components } from './schema';

export type Account = components['schemas']['AccountOut'];
export type AccountCreate = components['schemas']['AccountCreate'];
export type Credentials = components['schemas']['Credentials'];
type Session = components['schemas']['SessionOut'];
type SessionEnd = 'anonymous' | 'expired' | 'signed-out';
type SessionState = { session: Session | null; end: SessionEnd | null };
export const SESSION_KEY = ['session'] as const;
export const ACCOUNTS_KEY = ['accounts'] as const;

function isIdentity(value: unknown): value is Session['account'] {
  return typeof value === 'object' && value !== null
    && 'id' in value && typeof value.id === 'number' && Number.isSafeInteger(value.id)
    && 'username' in value && typeof value.username === 'string'
    && 'role' in value && (value.role === 'admin' || value.role === 'dispatcher');
}

function isAccount(value: unknown): value is Account {
  return isIdentity(value) && 'disabled_at' in value
    && (value.disabled_at === null || typeof value.disabled_at === 'string');
}

function parseSession(value: unknown): Session {
  if (!value || typeof value !== 'object' || !('account' in value) || !isIdentity(value.account)
    || !('csrf_token' in value) || typeof value.csrf_token !== 'string' || !value.csrf_token
    || !('expires_at' in value) || typeof value.expires_at !== 'string' || !Number.isFinite(Date.parse(value.expires_at))) {
    throw new Error('The API returned an invalid session.');
  }
  return { account: value.account, csrf_token: value.csrf_token, expires_at: value.expires_at };
}

export function updateSession(client: QueryClient, session: Session | null, end: SessionEnd = 'anonymous') {
  setSessionToken(session?.csrf_token ?? null);
  const previous = client.getQueryData<SessionState>(SESSION_KEY)?.session;
  if (!session || previous?.account.id !== session.account.id || previous?.account.role !== session.account.role) {
    const protectedQueries = { predicate: (query: { queryKey: readonly unknown[] }) => query.queryKey[0] !== SESSION_KEY[0] };
    void client.cancelQueries(protectedQueries);
    client.removeQueries(protectedQueries);
    client.getMutationCache().clear();
  }
  const state = { session, end: session ? null : end };
  client.setQueryData(SESSION_KEY, state);
  return state;
}

export function sessionOptions(client: QueryClient) {
  return queryOptions({
    queryKey: SESSION_KEY,
    staleTime: 30_000,
    retry: false,
    enabled: !__MOCK_API__,
    queryFn: async ({ signal }): Promise<SessionState> => {
      try {
        const session = parseSession(await getJson('/auth/session', signal));
        signal.throwIfAborted();
        return updateSession(client, session);
      } catch (error) {
        signal.throwIfAborted();
        if (!(error instanceof ApiError) || error.status !== 401) throw error;
        const previous = client.getQueryData<SessionState>(SESSION_KEY);
        return updateSession(client, null, previous?.session ? 'expired' : previous?.end ?? 'anonymous');
      }
    },
  });
}

export function useSession() {
  return useQuery(sessionOptions(useQueryClient()));
}

export async function signIn(client: QueryClient, credentials: Credentials) {
  await client.cancelQueries({ queryKey: SESSION_KEY });
  updateSession(client, parseSession(await postJson('/auth/login', credentials)));
}

export async function signOut(client: QueryClient) {
  await client.cancelQueries({ queryKey: SESSION_KEY });
  try {
    await postJson('/auth/logout', {});
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error;
  }
  await client.cancelQueries({ queryKey: SESSION_KEY });
  updateSession(client, null, 'signed-out');
}

export async function listAccounts(signal: AbortSignal) {
  const value = await getJson('/accounts', signal);
  if (!Array.isArray(value) || !value.every(isAccount)) throw new Error('The API returned an invalid account list.');
  return value;
}

export async function createAccount(input: AccountCreate) {
  await postJson('/accounts', input);
}

export async function disableAccount(id: number) {
  await postJson(`/accounts/${id}/disable`, {});
}
