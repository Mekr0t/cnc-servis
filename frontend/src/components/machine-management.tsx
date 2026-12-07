import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ApiError } from '@/api/client';
import type { MachineDetail } from '@/api/machine-detail-contract';
import { useArchivedMachines, useCustomers, useMachineRecord } from '@/api/machine-management';
import { LoadError } from './load-error';
import { Button } from './ui/button';

function machineError(error: unknown, fallback: string) {
  if (!(error instanceof ApiError)) return fallback;
  if (error.detail === 'machine_code_taken') return 'This machine code is already registered. Use a unique code.';
  if (error.detail === 'machine_has_open_work_orders') {
    return 'Complete or cancel all open work orders for this machine before archiving it.';
  }
  if (error.detail === 'machine_archived') return 'This machine was archived. Reload its detail to view the history.';
  if (error.status === 403) return 'This session could not authorize the change. Reload and try again.';
  if (error.status === 422) return 'Check the machine fields and select an existing customer.';
  return fallback;
}

export function MachineRecordForm({ machine, onSaved, onCancel }: {
  machine?: MachineDetail;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const customers = useCustomers();
  const change = useMachineRecord();
  const [validation, setValidation] = useState('');
  const title = machine ? 'Edit machine' : 'Add machine';

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const name = String(data.get('name')).trim();
    const model = String(data.get('model')).trim();
    const customerId = Number(data.get('customer_id'));
    const criticality = data.get('criticality');
    const variant = data.get('quality_variant');
    if (!name || !model || (criticality !== 'A' && criticality !== 'B' && criticality !== 'C')
      || (variant !== 'L' && variant !== 'M' && variant !== 'H')) {
      setValidation('Enter a machine name and model and select criticality and quality variant.');
      return;
    }
    if (!Number.isSafeInteger(customerId) || customerId < 1) {
      setValidation('Select a customer.');
      return;
    }
    setValidation('');
    change.mutate({ id: machine?.id, input: {
      customer_id: customerId,
      code: String(data.get('code')).toUpperCase(),
      name, model, criticality, quality_variant: variant,
      installed_at: String(data.get('installed_at')) || null,
    } }, { onSuccess: onSaved });
  }

  return <form className="record-form" onSubmit={submit}>
    <fieldset disabled={change.isPending}>
      <legend>{title}</legend>
      {customers.isPending && <p role="status">Loading customers…</p>}
      {customers.isError && <LoadError message="Could not load customers." busy={customers.isFetching}
        onRetry={() => void customers.refetch()} />}
      {customers.data?.length === 0 && <p>No customers are available for assignment.</p>}
      <label>Machine code<input name="code" required maxLength={32} pattern={'[A-Za-z0-9][A-Za-z0-9\\-]*'}
        aria-describedby="code-help" defaultValue={machine?.code} />
        <small id="code-help">Use letters, numbers or hyphens.</small></label>
      <label>Name<input name="name" required maxLength={120} defaultValue={machine?.name} /></label>
      <label>Model<input name="model" required maxLength={120} defaultValue={machine?.model} /></label>
      {customers.data && <label>Customer<select name="customer_id" defaultValue={machine?.customer_id ?? ''} required
        disabled={!customers.data.length}>
        <option value="">Select a customer</option>
        {machine && !customers.data.some(({ id }) => id === machine.customer_id)
          && <option value={machine.customer_id}>{machine.customer_name}</option>}
        {customers.data.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
      </select></label>}
      <label>Criticality<select name="criticality" defaultValue={machine?.criticality ?? 'B'}>
        {['A', 'B', 'C'].map((value) => <option key={value}>{value}</option>)}
      </select></label>
      <label>Quality variant<select name="quality_variant" defaultValue={machine?.quality_variant ?? 'M'}>
        {['L', 'M', 'H'].map((value) => <option key={value}>{value}</option>)}
      </select></label>
      <label>Installation date<input name="installed_at" type="date" defaultValue={machine?.installed_at ?? ''} /></label>
      <div className="record-actions">
        <Button type="submit" disabled={!customers.data?.length}>{change.isPending ? 'Saving…' : machine ? 'Save changes' : 'Register machine'}</Button>
        <Button type="button" onClick={onCancel}>Cancel</Button>
      </div>
    </fieldset>
    {validation && <p className="load-error" role="alert">{validation}</p>}
    {change.isError && <p className="load-error" role="alert">{machineError(change.error, 'Could not save the machine. Try again.')}</p>}
  </form>;
}

export function ArchiveMachine({ machine, onCancel, onArchived }: {
  machine: MachineDetail;
  onCancel: () => void;
  onArchived: () => void;
}) {
  const archive = useMachineRecord();
  return <section className="record-form" aria-labelledby="archive-title">
    <h2 id="archive-title" className="font-semibold">Archive {machine.code}?</h2>
    <p>Archived machines leave the active fleet and stop receiving readings. Their history remains available.</p>
    <div className="record-actions mt-3">
      <Button type="button" className="bg-[var(--tone-danger)]" disabled={archive.isPending}
        onClick={() => archive.mutate({ id: machine.id, archive: true }, { onSuccess: onArchived })}>
        {archive.isPending ? 'Archiving…' : 'Confirm archive'}
      </Button>
      <Button type="button" disabled={archive.isPending} onClick={onCancel}>Cancel</Button>
    </div>
    {archive.isError && <p className="load-error" role="alert">{machineError(archive.error, 'Could not archive this machine. Try again.')}</p>}
  </section>;
}

function ArchivedMachineList() {
  const machines = useArchivedMachines();
  if (machines.isPending) return <p className="empty" role="status">Loading archived machines…</p>;
  if (machines.isError) return <LoadError message="Could not load archived machines." busy={machines.isFetching}
    onRetry={() => void machines.refetch()} />;
  if (!machines.data.length) return <p className="empty">There are no archived machines.</p>;
  return <ul className="record-actions">{machines.data.map(({ id, code, name }) => <li key={id}>
    <Link className="back" to={`/machines/${id}`}>{code} — {name}</Link>
  </li>)}</ul>;
}

export function ArchivedMachines() {
  const [expanded, setExpanded] = useState(false);
  return <details className="mt-6" onToggle={(event) => setExpanded(event.currentTarget.open)}>
    <summary className="cursor-pointer font-semibold">Archived machines</summary>
    {expanded && <ArchivedMachineList />}
  </details>;
}
