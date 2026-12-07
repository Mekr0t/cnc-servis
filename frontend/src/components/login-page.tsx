import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useState, type FormEvent } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { signIn, useSession } from '@/api/session';
import { Button } from './ui/button';

function loginError(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 401) return 'That username or password was incorrect.';
    if (error.status === 429) return 'Too many attempts. Wait a moment and try again.';
    if (error.status === 403) return 'Open CNC Servis from its web address and try again.';
    if (error.status === 422) return 'Check the username and password and try again.';
  }
  return 'Could not sign in. Check your connection and try again.';
}

export function LoginPage() {
  const client = useQueryClient();
  const session = useSession();
  const location = useLocation();
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  useEffect(() => { document.title = 'Sign in | CNC Servis'; }, []);

  const target: { pathname?: string; search?: string; hash?: string } | undefined = location.state?.returnTo;
  const origin = window.location.origin;
  const destination = typeof target?.pathname === 'string' && URL.canParse(target.pathname, origin)
    ? new URL(target.pathname, origin) : null;
  const safeTarget = destination?.origin === origin && destination.pathname !== '/login';
  if (__MOCK_API__ || session.data?.session) {
    return <Navigate to={safeTarget ? { pathname: destination.pathname, search: target?.search, hash: target?.hash } : '/'} replace />;
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setMessage('');
    setBusy(true);
    try {
      await signIn(client, { username: String(data.get('username')).trim(), password: String(data.get('password')) });
      form.reset();
    } catch (error) {
      setMessage(loginError(error));
    } finally {
      setBusy(false);
    }
  }

  return <>
    <header className="screen-title"><h1>Sign in</h1></header>
    {session.data?.end === 'expired' && <p className="empty" role="status">Your session ended. Sign in to continue.</p>}
    <form className="record-form" onSubmit={(event) => void submit(event)}>
      <fieldset disabled={busy}>
        <label>Username<input name="username" autoComplete="username" required maxLength={64} /></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required maxLength={128} /></label>
        <Button type="submit">{busy ? 'Signing in…' : 'Sign in'}</Button>
      </fieldset>
      {message && <p className="load-error" role="alert">{message}</p>}
    </form>
  </>;
}
