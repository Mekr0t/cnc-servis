import { Bot, Send, Trash2, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';
import {
  assistantErrorMessage, MAX_HISTORY, MAX_MESSAGE_CHARS, useAssistantChat,
} from '@/api/assistant';
import type { AssistantMessage } from '@/api/assistant';
import { Button } from './ui/button';

type Turn = AssistantMessage & { sources?: string[]; truncated?: boolean };

const EXAMPLES = [
  'Which machine is most at risk right now?',
  'Why is the top recommendation P1?',
  'Which work orders are still open?',
  'Ktorý stroj má najvyššie riziko?',
];

function MessageText({ text }: { text: string }) {
  const blocks: { bullets: boolean; lines: string[] }[] = [];
  for (const line of text.split('\n')) {
    const bullet = /^\s*[-*]\s+/.test(line);
    const last = blocks[blocks.length - 1];
    if (last && last.bullets === bullet) last.lines.push(line);
    else blocks.push({ bullets: bullet, lines: [line] });
  }
  return (
    <>
      {blocks.map((block, index) => block.bullets ? (
        <ul key={index} className="assistant-bullets">
          {block.lines.map((line, i) => <li key={i}>{line.replace(/^\s*[-*]\s+/, '')}</li>)}
        </ul>
      ) : (
        <p key={index} className="assistant-text">{block.lines.join('\n')}</p>
      ))}
    </>
  );
}

export function AssistantPanel({ open, onClose, machineId }: {
  open: boolean; onClose: () => void; machineId: number | null;
}) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState('');
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const chat = useAssistantChat();

  useEffect(() => {
    if (open) inputRef.current?.focus();
  }, [open]);
  useEffect(() => { endRef.current?.scrollIntoView?.({ block: 'end' }); }, [turns, chat.isPending, chat.isError]);

  function ask(history: Turn[]) {
    const messages = history.slice(-MAX_HISTORY).map(({ role, content }) => ({ role, content }));
    chat.mutate({ messages, machine_id: machineId }, {
      onSuccess: (response) => setTurns([...history,
        { role: 'assistant', content: response.answer, sources: response.sources,
          truncated: response.truncated }]),
    });
  }

  function send(text: string) {
    const content = text.trim();
    if (!content || content.length > MAX_MESSAGE_CHARS || chat.isPending) return;
    const history: Turn[] = [...turns, { role: 'user', content }];
    setTurns(history);
    setDraft('');
    ask(history);
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      send(draft);
    }
  }

  // Escape only counts while focus is inside the panel, not on other pages' inputs.
  function onPanelKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key === 'Escape') {
      event.stopPropagation();
      onClose();
    }
  }

  function clear() {
    chat.reset();
    setTurns([]);
    setDraft('');
    inputRef.current?.focus();
  }

  if (!open) return null;
  const lastIsUser = turns[turns.length - 1]?.role === 'user';

  return (
    <aside className="assistant-panel" role="dialog" aria-labelledby="assistant-title" onKeyDown={onPanelKeyDown}>
      <header className="assistant-head">
        <h2 id="assistant-title"><Bot aria-hidden="true" size={18} /> Assistant</h2>
        <div>
          <button type="button" className="assistant-icon" onClick={clear} disabled={turns.length === 0}
            aria-label="Clear conversation" title="Clear conversation"><Trash2 aria-hidden="true" size={16} /></button>
          <button type="button" className="assistant-icon" onClick={onClose}
            aria-label="Close assistant" title="Close assistant"><X aria-hidden="true" size={16} /></button>
        </div>
      </header>
      {machineId !== null && <p className="assistant-context">Context: machine #{machineId}</p>}
      <div className="assistant-log" role="log" aria-live="polite" aria-label="Conversation">
        {turns.length === 0 && !chat.isPending && (
          <div className="assistant-empty">
            <p>Ask a read-only question about the fleet, recommendations or work orders. English or Slovak.</p>
            <ul>
              {EXAMPLES.map((example) => (
                <li key={example}>
                  <button type="button" onClick={() => send(example)}>{example}</button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {turns.map((turn, index) => (
          <div key={index} className="assistant-turn" data-role={turn.role}>
            <span className="assistant-who">{turn.role === 'user' ? 'You' : 'Assistant'}</span>
            <MessageText text={turn.content} />
            {turn.truncated && <p className="assistant-truncated">The answer was cut short.</p>}
            {turn.sources && turn.sources.length > 0 && (
              <p className="assistant-sources">Based on: {turn.sources.join(', ')}</p>
            )}
          </div>
        ))}
        {chat.isPending && (
          <p className="assistant-typing" role="status">
            <span className="sr-only">The assistant is typing</span>
            <span aria-hidden="true">●●●</span>
          </p>
        )}
        {chat.isError && lastIsUser && (
          <div className="assistant-error">
            <p role="alert">{assistantErrorMessage(chat.error)}</p>
            <Button type="button" onClick={() => ask(turns)}>Retry</Button>
          </div>
        )}
        <div ref={endRef} />
      </div>
      <form className="assistant-form" onSubmit={(event) => { event.preventDefault(); send(draft); }}>
        <label htmlFor="assistant-input" className="sr-only">Your question</label>
        <textarea id="assistant-input" ref={inputRef} rows={3} value={draft} maxLength={MAX_MESSAGE_CHARS}
          onChange={(event) => setDraft(event.target.value)} onKeyDown={onKeyDown}
          placeholder="Ask a question (Enter to send, Shift+Enter for a new line)" />
        <div className="assistant-actions">
          <span className="assistant-count" aria-live="off">{draft.length} / {MAX_MESSAGE_CHARS}</span>
          <Button type="submit" disabled={chat.isPending || draft.trim() === ''}>
            <Send aria-hidden="true" size={16} /> {chat.isPending ? 'Waiting…' : 'Send'}
          </Button>
        </div>
      </form>
    </aside>
  );
}
