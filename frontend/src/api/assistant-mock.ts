import type { AssistantChatRequest, AssistantChatResponse } from './assistant';

// Sample answer used only in development. The live answer comes from POST /assistant/chat.
export function getSampleAssistantAnswer(request: AssistantChatRequest): AssistantChatResponse {
  const scope = request.machine_id == null ? 'the fleet' : `machine #${request.machine_id}`;
  return {
    answer: `This is sample data from development mode, not the live system. Answer for ${scope}:\n- CNC-03 has the highest failure risk (priority P1).\n- Recommended action: inspect the spindle drive.`,
    sources: ['fleet summary (sample)', 'open recommendations (sample)'],
    model: 'sample-mock',
    context_at: new Date().toISOString(),
    truncated: false,
  };
}
