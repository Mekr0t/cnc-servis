import { useQueryClient } from '@tanstack/react-query';
import { Users } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { ApiError, sessionEvents } from '@/api/client';
import { signOut, updateSession, useSession } from '@/api/session';
import { LoadError } from './load-error';
import { AppLayout, Screen, type Section } from './screens';
import { Button } from './ui/button';

export function SessionBoundary() {
  const client = useQueryClient();
  const session = useSession();
  const current = session.data?.session;
  const expiresAt = current?.account.id === 0 ? undefined : current?.expires_at;

  useEffect(() => {
    const expire = () => updateSession(client, null, 'expired');
    sessionEvents.addEventListener('expired', expire);
    return () => sessionEvents.removeEventListener('expired', expire);
  }, [client]);

  useEffect(() => {
    if (!expiresAt) return;
    const timer = window.setTimeout(
      () => updateSession(client, null, 'expired'),
      Math.max(0, Date.parse(expiresAt) - Date.now()),
    );
    return () => window.clearTimeout(timer);
  }, [client, expiresAt]);

  return <Outlet />;
}

export function SessionLayout({ sections }: { sections: Section[] }) {
  const client = useQueryClient();
  const location = useLocation();
  const session = useSession();
  const [logout, setLogout] = useState<'idle' | 'pending' | 'error'>('idle');

  if (__MOCK_API__) return <AppLayout sections={sections} />;
  if (session.isError && !session.data) {
    return <main><LoadError message="Could not check your session."
      busy={session.isFetching} onRetry={() => void session.refetch()} /></main>;
  }
  if (!session.data) return <main><p role="status">Checking your session…</p></main>;
  const account = session.data.session?.account;
  if (!account) {
    if (session.data.end === 'signed-out' || logout === 'pending') return <Navigate to="/login" replace />;
    const { pathname, search, hash } = location;
    return <Navigate to="/login" replace state={{ returnTo: { pathname, search, hash } }} />;
  }
  const links = account.role === 'admin'
    ? [...sections, { path: '/accounts', title: 'Accounts', icon: Users }]
    : sections;

  async function logoutCurrentSession() {
    setLogout('pending');
    try {
      await signOut(client);
    } catch (error) {
      if (error instanceof ApiError && error.status === 403) void session.refetch();
      setLogout('error');
    }
  }

  return <AppLayout sections={links} account={
    <div className="rail-account">
      <p>{account.username}<small>{account.role === 'admin' ? 'Administrator' : 'Dispatcher'}</small></p>
      {account.id !== 0 && <Button type="button" className="border border-current bg-transparent" disabled={logout === 'pending'}
        onClick={() => void logoutCurrentSession()}>{logout === 'pending' ? 'Signing out…' : 'Sign out'}</Button>}
      {logout === 'error' && <p role="alert">Could not sign out. Try again.</p>}
    </div>
  } />;
}

export function RequireAdmin() {
  const session = useSession();
  if (session.data?.session?.account.role === 'admin') return <Outlet />;
  return <Screen title="Access denied" description="Only administrators can manage accounts." backToFleet />;
}
