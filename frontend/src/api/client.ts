export class ApiError extends Error {
  constructor(public readonly status: number, public readonly detail?: string) {
    super(`The API returned HTTP ${status}.`);
  }
}

let csrfToken: string | null = null;
export const sessionEvents = new EventTarget();

export function setSessionToken(token: string | null) {
  csrfToken = token;
}

async function requestJson(path: string, init?: RequestInit): Promise<unknown> {
  const headers = new Headers(init?.headers);
  const token = csrfToken;
  headers.set('Accept', 'application/json');
  if (token && init?.method && path !== '/auth/login') headers.set('X-CSRF-Token', token);
  const response = await fetch(`/api/v1${path}`, { ...init, headers, credentials: 'same-origin' });

  if (!response.ok) {
    if (response.status === 401 && token && token === csrfToken && path !== '/auth/login' && path !== '/auth/logout') {
      sessionEvents.dispatchEvent(new Event('expired'));
    }
    const body: unknown = await response.json().catch(() => undefined);
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : undefined;
    throw new ApiError(response.status, typeof detail === 'string' ? detail : undefined);
  }
  return response.status === 204 ? undefined : response.json();
}

export function getJson(path: string, signal?: AbortSignal): Promise<unknown> {
  return requestJson(path, { signal });
}

function sendJson(method: 'PATCH' | 'POST', path: string, body: object, signal?: AbortSignal): Promise<unknown> {
  return requestJson(path, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  });
}

export function patchJson(path: string, body: object): Promise<unknown> {
  return sendJson('PATCH', path, body);
}

export function postJson(path: string, body: object, signal?: AbortSignal): Promise<unknown> {
  return sendJson('POST', path, body, signal);
}
