import { ArrowLeft, Bot, Factory } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, NavLink, Outlet, useMatch } from 'react-router-dom';
import { AssistantPanel } from './assistant-panel';
import { supportsViewTransitions } from '@/lib/navigation';

type Section = { path: string; title: string; icon: LucideIcon; lazy?: () => Promise<unknown> };

export function AppLayout({ sections }: { sections: Section[] }) {
  const [assistantOpen, setAssistantOpen] = useState(false);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const closeAssistant = useCallback(() => {
    setAssistantOpen(false);
    triggerRef.current?.focus();
  }, []);
  const machineMatch = useMatch('/machines/:id');
  const machineId = machineMatch?.params.id !== undefined && /^\d+$/.test(machineMatch.params.id)
    ? Number(machineMatch.params.id) : null;

  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside className="rail">
        <Link to="/" className="brand" viewTransition={supportsViewTransitions}>
          <Factory aria-hidden="true" size={22} />
          CNC Servis
        </Link>
        <nav aria-label="Main navigation">
          <ul>
            {sections.map(({ path, title, icon: Icon, lazy }) => (
              <li key={path}>
                <NavLink to={path} end={path === '/'} viewTransition={supportsViewTransitions}
                  onFocus={() => { void lazy?.().catch(() => undefined); }}
                  onPointerEnter={() => { void lazy?.().catch(() => undefined); }}>
                  <Icon aria-hidden="true" size={18} />
                  {title}
                </NavLink>
              </li>
            ))}
            <li>
              <button type="button" ref={triggerRef} className="rail-button" aria-expanded={assistantOpen}
                aria-haspopup="dialog" onClick={() => setAssistantOpen((open) => !open)}>
                <Bot aria-hidden="true" size={18} />
                Assistant
              </button>
            </li>
          </ul>
        </nav>
      </aside>
      <AssistantPanel open={assistantOpen} onClose={closeAssistant} machineId={machineId} />
      <main id="main-content" className="app-content" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}

type ScreenProps = {
  title: string;
  description: string;
  backToFleet?: boolean;
};

export function Screen({ title, description, backToFleet }: ScreenProps) {
  useEffect(() => {
    document.title = `${title} | CNC Servis`;
  }, [title]);

  return (
    <>
      {backToFleet && (
        <Link className="back" to="/" viewTransition={supportsViewTransitions}>
          <ArrowLeft aria-hidden="true" size={16} /> Fleet overview
        </Link>
      )}
      <header className="screen-title"><h1>{title}</h1></header>
      <p className="empty">{description}</p>
    </>
  );
}
