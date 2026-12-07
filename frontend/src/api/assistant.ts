import { useMutation } from '@tanstack/react-query';
import { ApiError, postJson } from './client';
import { getSampleAssistantAnswer } from './assistant-mock';
import type { components } from './schema';

export type AssistantChatRequest = components['schemas']['ChatRequest'];
export type AssistantChatResponse = components['schemas']['ChatResponse'];
export type AssistantMessage = components['schemas']['ChatMessage'];

export const MAX_MESSAGE_CHARS = 1000;
export const MAX_HISTORY = 10;

function isResponse(value: unknown): value is AssistantChatResponse {
  if (typeof value !== 'object' || value === null) return false;
  const { answer, language, sources, model, context_at } = value as Record<string, unknown>;
  return typeof answer === 'string' && answer.length > 0 && (language === 'en' || language === 'sk')
    && Array.isArray(sources) && sources.every((source) => typeof source === 'string')
    && typeof model === 'string' && typeof context_at === 'string' && Number.isFinite(Date.parse(context_at));
}

export function assistantErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 503) return 'The assistant is not configured on this server.';
    if (error.status === 429) return 'Too many questions right now. Try again in a minute.';
    if (error.status === 404) return 'Machine not found.';
  }
  return 'The assistant is unavailable. Try again.';
}

export function useAssistantChat() {
  return useMutation({
    mutationFn: async (request: AssistantChatRequest): Promise<AssistantChatResponse> => {
      if (__MOCK_API__) return getSampleAssistantAnswer(request);
      const response = await postJson('/assistant/chat', request);
      if (!isResponse(response)) throw new Error('The API returned an invalid assistant answer.');
      return response;
    },
  });
}
