export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(`The API returned HTTP ${status}.`);
  }
}

async function requestJson(path: string, init?: RequestInit): Promise<unknown> {
  const headers = new Headers(init?.headers);
  headers.set('Accept', 'application/json');
  const response = await fetch(`/api/v1${path}`, { ...init, headers });

  if (!response.ok) throw new ApiError(response.status);
  return response.json();
}

export function getJson(path: string, signal?: AbortSignal): Promise<unknown> {
  return requestJson(path, { signal });
}

export function patchJson(path: string, body: object): Promise<unknown> {
  return requestJson(path, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}
