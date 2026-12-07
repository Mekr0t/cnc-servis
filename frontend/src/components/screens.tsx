import { ArrowLeft, Factory } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { useEffect } from 'react';
import { Link, NavLink, Outlet } from 'react-router-dom';
import { supportsViewTransitions } from '@/lib/navigation';

type Section = { path: string; title: string; icon: LucideIcon; lazy?: () => Promise<unknown> };

export function AppLayout({ sections }: { sections: Section[] }) {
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
          </ul>
        </nav>
      </aside>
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
