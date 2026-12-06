import { ArrowLeft, Factory, Server } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { useEffect } from 'react';
import { Link, NavLink, Outlet } from 'react-router-dom';
import { useHealth } from '@/api/health';
import { Button } from './ui/button';

type Section = { path: string; title: string; icon: LucideIcon };

export function AppLayout({ sections }: { sections: Section[] }) {
  return (
    <div className="shell">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <aside className="rail">
        <Link to="/" className="brand">
          <Factory aria-hidden="true" size={22} />
          CNC Servis
        </Link>
        <nav aria-label="Main navigation">
          <ul>
            {sections.map(({ path, title, icon: Icon }) => (
              <li key={path}>
                <NavLink to={path} end={path === '/'}>
                  <Icon aria-hidden="true" size={18} />
                  {title}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
      <main id="main-content" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}

function ApiStatus() {
  const health = useHealth();
  return (
    <section className="connection" aria-labelledby="api-heading">
      <Server aria-hidden="true" size={20} />
      <div>
        <h2 id="api-heading">{__MOCK_API__ ? 'Development API' : 'Service connection'}</h2>
        {health.isPending && <p role="status">Checking the service…</p>}
        {health.isError && <p role="alert">Could not reach the service. Check the API and try again.</p>}
        {health.data && (
          <p role="status">
            {__MOCK_API__ ? 'Using sample data.' : health.data.db ? 'API and database are available.' : 'The API is available. The database is unavailable.'}
          </p>
        )}
      </div>
      {health.isError && (
        <Button type="button" onClick={() => void health.refetch()} disabled={health.isFetching}>
          {health.isFetching ? 'Checking…' : 'Retry'}
        </Button>
      )}
    </section>
  );
}

type ScreenProps = {
  title: string;
  description: string;
  showHealth?: boolean;
  backToFleet?: boolean;
};

export function Screen({ title, description, showHealth, backToFleet }: ScreenProps) {
  useEffect(() => {
    document.title = `${title} | CNC Servis`;
  }, [title]);

  return (
    <>
      {backToFleet && (
        <Link className="back" to="/"><ArrowLeft aria-hidden="true" size={16} /> Fleet overview</Link>
      )}
      <header className="screen-title"><h1>{title}</h1></header>
      <p className="empty">{description}</p>
      {showHealth && <ApiStatus />}
    </>
  );
}
