import type { AssistantChatRequest, AssistantChatResponse } from './assistant';

// Sample answer used only in development. The live answer comes from POST /assistant/chat.
export function getSampleAssistantAnswer(request: AssistantChatRequest): AssistantChatResponse {
  const last = request.messages[request.messages.length - 1]?.content ?? '';
  const slovak = /[äčďĺľňôŕšťž]|ktor|stroj|riziko/i.test(last);
  const scope = request.machine_id == null ? 'the fleet' : `machine #${request.machine_id}`;
  const answer = slovak
    ? `Toto su ukazkove data z vyvojoveho rezimu, nie zivy system.\n- Najvyssie riziko ma stroj CNC-03 (priorita P1).\n- Doporucena akcia: kontrola pohonu vretena.`
    : `This is sample data from development mode, not the live system. Answer for ${scope}:\n- CNC-03 has the highest failure risk (priority P1).\n- Recommended action: inspect the spindle drive.`;
  return {
    answer,
    language: slovak ? 'sk' : 'en',
    sources: ['fleet summary (sample)', 'open recommendations (sample)'],
    model: 'sample-mock',
    context_at: new Date().toISOString(),
  };
}
