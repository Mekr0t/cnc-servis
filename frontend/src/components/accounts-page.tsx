import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState, type FormEvent } from 'react';
import { ApiError } from '@/api/client';
import { ACCOUNTS_KEY, createAccount, disableAccount, listAccounts, useSession } from '@/api/session';
import { displayDate } from '@/lib/formats';
import { LoadError } from './load-error';
import { Button } from './ui/button';

function accountError(error: unknown, fallback: string) {
  if (!(error instanceof ApiError)) return fallback;
  if (error.status === 403) return 'This session could not authorize the change. Reload and try again.';
  if (error.status === 422) return 'Check the username, password and role.';
  if (error.detail === 'username_taken') return 'That username is already in use. Choose another.';
  if (error.detail === 'cannot_disable_self') return 'You cannot disable your own account.';
  if (error.detail === 'last_admin') return 'At least one administrator must remain enabled.';
  return fallback;
}

function CreateAccount({ onCreated }: { onCreated: () => void }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    setBusy(true);
    setMessage('');
    try {
      await createAccount({
        username: String(fields.get('username')).trim().toLowerCase(),
        password: String(fields.get('password')),
        role: fields.get('role') === 'admin' ? 'admin' : 'dispatcher',
      });
      form.reset();
      onCreated();
    } catch (error) {
      setMessage(accountError(error, 'Could not create the account. Try again.'));
    } finally {
      setBusy(false);
    }
  }
  return <form className="record-form" onSubmit={(event) => void submit(event)}>
    <fieldset disabled={busy}>
      <legend>Create account</legend>
      <label>Username
        <input name="username" required maxLength={64} pattern={'[a-zA-Z0-9][a-zA-Z0-9._\\-]*'} autoComplete="off"
          aria-describedby="username-help" />
        <small id="username-help">Use letters, numbers, periods, underscores or hyphens.</small>
      </label>
      <label>Password
        <input name="password" type="password" minLength={12} maxLength={128} required autoComplete="new-password"
          aria-describedby="password-help" />
        <small id="password-help">Use at least 12 characters.</small>
      </label>
      <label>Role<select name="role" defaultValue="dispatcher"><option value="dispatcher">Dispatcher</option>
        <option value="admin">Administrator</option></select></label>
      <Button type="submit">{busy ? 'Creating…' : 'Create account'}</Button>
    </fieldset>
    {message && <p className="load-error" role="alert">{message}</p>}
  </form>;
}

export function AccountsPage() {
  const client = useQueryClient();
  const session = useSession();
  const accounts = useQuery({ queryKey: ACCOUNTS_KEY, queryFn: ({ signal }) => listAccounts(signal), retry: false });
  const [selected, setSelected] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState({ message: '', error: false });
  useEffect(() => { document.title = 'Accounts | CNC Servis'; }, []);

  function refresh(message: string) {
    setFeedback({ message, error: false });
    void client.invalidateQueries({ queryKey: ACCOUNTS_KEY });
  }
  async function disable(id: number) {
    setBusy(true);
    setFeedback({ message: '', error: false });
    try {
      await disableAccount(id);
      setSelected(null);
      refresh('Account disabled.');
    } catch (error) {
      setFeedback({ message: accountError(error, 'Could not disable the account. Try again.'), error: true });
    } finally {
      setBusy(false);
    }
  }

  if (accounts.error instanceof ApiError && accounts.error.status === 403) {
    return <><header className="screen-title"><h1>Access denied</h1></header>
      <p className="empty" role="alert">This session cannot view accounts.</p></>;
  }
  return <>
    <header className="screen-title"><h1>Accounts</h1></header>
    <CreateAccount onCreated={() => refresh('Account created.')} />
    {feedback.message && <p className={feedback.error ? 'load-error' : 'empty'}
      role={feedback.error ? 'alert' : 'status'}>{feedback.message}</p>}
    {accounts.isPending && <p className="empty" role="status">Loading accounts…</p>}
    {accounts.isError && <LoadError message="Could not load accounts." busy={accounts.isFetching}
      onRetry={() => void accounts.refetch()} />}
    {accounts.data?.length === 0 && <p className="empty">There are no accounts.</p>}
    {!!accounts.data?.length && <div className="machine-table-wrap" role="region" aria-label="Accounts" tabIndex={0}>
      <table>
        <caption>Internal accounts</caption>
        <thead><tr>{['Username', 'Role', 'Status', 'Action'].map((value) => <th key={value} scope="col">{value}</th>)}</tr></thead>
        <tbody>{accounts.data.map((account) => <tr key={account.id}>
          <th scope="row">{account.username}</th>
          <td>{account.role === 'admin' ? 'Administrator' : 'Dispatcher'}</td>
          <td>{account.disabled_at ? `Disabled ${displayDate(account.disabled_at)}` : 'Active'}</td>
          <td>{account.id === session.data?.session?.account.id ? 'Current account' : account.disabled_at ? '—'
            : selected === account.id ? <div className="record-actions">
              <span>End access for {account.username}?</span>
              <Button type="button" disabled={busy} onClick={() => void disable(account.id)}>Confirm disable</Button>
              <Button type="button" disabled={busy} onClick={() => setSelected(null)}>Cancel</Button>
            </div> : <Button type="button" disabled={busy} aria-label={`Disable ${account.username}`}
              onClick={() => setSelected(account.id)}>Disable</Button>}</td>
        </tr>)}</tbody>
      </table>
    </div>}
  </>;
}
