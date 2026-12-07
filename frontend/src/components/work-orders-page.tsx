import { useEffect, useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { editableOrderStatuses, isEditableOrderStatus, orderStatuses, type DispatchWorkOrder, type OrderChange, type UpdateOrder } from '@/api/dispatch-contract';
import { useDispatchOrders, useTechnicians, useWorkOrderChange } from '@/api/dispatch';
import { asLocalInput, formDate, optionalId, technicianLabel } from '@/lib/dispatch-format';
import { displayDate, euros } from '@/lib/formats';
import { TechnicianField } from './dispatch-shared';
import { LoadError } from './load-error';
import { Priority, WorkOrderStatus } from './status-badge';
import { Button } from './ui/button';

function WorkOrderDetail({ order, submit, busy, completed }: {
  order: DispatchWorkOrder; submit: (command: OrderChange) => void; busy: boolean; completed: boolean;
}) {
  const editable = order.status !== 'done' && order.status !== 'cancelled' && !completed;
  const technicians = useTechnicians(editable);
  const plannedInput = asLocalInput(order.planned_for);
  const availableStatuses = order.status === 'new' ? ['new', 'planned', 'in_progress'] as const
    : order.status === 'planned' ? ['planned', 'in_progress'] as const : ['in_progress'] as const;

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const status = String(data.get('status') ?? '');
    if (!isEditableOrderStatus(status) || !availableStatuses.some((value) => value === status)) return;

    const input: UpdateOrder = {};
    if (status !== order.status) input.status = status;
    const planned = data.get('plannedFor');
    if (typeof planned === 'string' && planned !== plannedInput) {
      const date = formDate(data, 'plannedFor');
      if (planned !== '' && date === undefined) return;
      input.planned_for = date ?? null;
    }
    const technician = data.get('technician');
    if (typeof technician === 'string') {
      const id = optionalId(technician) ?? null;
      if (id !== order.technician_id) input.technician_id = id;
    }
    if (Object.keys(input).length) submit({ kind: 'update', id: order.id, input });
  }

  function complete(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (order.status !== 'in_progress') return;
    const data = new FormData(event.currentTarget);
    const notes = String(data.get('notes') ?? '').trim();
    const cost = data.get('actualCost');
    const actual_cost_eur = typeof cost === 'string' && cost !== '' ? Number(cost) : undefined;
    if (actual_cost_eur !== undefined && (!Number.isFinite(actual_cost_eur) || actual_cost_eur < 0)) return;
    submit({ kind: 'complete', id: order.id, input: { actual_cost_eur, notes: notes || undefined } });
  }

  return (
    <section className="machine-panel dispatch-detail" aria-labelledby="order-title">
      <h2 id="order-title">Order #{order.id} / {order.action_name || order.action_code}</h2>
      <p className="record-meta"><Link to={`/machines/${order.machine_id}`}>{order.machine_code ?? `Machine #${order.machine_id}`}</Link>
        <Priority value={order.priority} /><WorkOrderStatus value={order.status} /></p>
      <dl className="dispatch-factors">
        <div><dt>Technician</dt><dd>{technicianLabel(order)}</dd></div>
        <div><dt>Planned for</dt><dd>{displayDate(order.planned_for)}</dd></div>
        {order.actual_cost_eur != null && <div><dt>Actual cost</dt><dd>{euros.format(order.actual_cost_eur)}</dd></div>}
        {order.completed_at && <div><dt>Completed</dt><dd>{displayDate(order.completed_at)}</dd></div>}
      </dl>
      {order.notes && <p className="dispatch-rationale"><strong>Completion notes</strong> {order.notes}</p>}
      {editable && (
        <>
          {order.status === 'in_progress' && <form className="dispatch-form" aria-label="Complete work order" onSubmit={complete}>
            <fieldset disabled={busy}>
              <legend>Complete order</legend>
              <div className="dispatch-form-grid">
                <div><label htmlFor="work-order-cost">Actual cost in euros (optional)</label>
                  <input id="work-order-cost" name="actualCost" type="number" min="0" step="0.01" /></div>
                <div><label htmlFor="work-order-notes">Completion notes (optional)</label>
                  <textarea id="work-order-notes" name="notes" rows={2} /></div>
              </div>
              <Button type="submit">{busy ? 'Saving…' : 'Complete order'}</Button>
            </fieldset>
          </form>}
          <form className="dispatch-form" aria-label="Update work order" onSubmit={save}
            key={`${order.status}/${order.technician_id}/${order.planned_for}`}>
            <fieldset disabled={busy}>
              <legend>Update order</legend>
              <div className="dispatch-form-grid">
                <TechnicianField id="work-order-tech" selected={order.technician_id}
                  items={technicians.data} unavailable={technicians.isError || technicians.isPending} />
                <div><label htmlFor="order-status">Status</label>
                  <select id="order-status" name="status" defaultValue={order.status}>
                    {availableStatuses.map((status) => <option key={status} value={status}>{editableOrderStatuses[status]}</option>)}
                  </select></div>
                <div><label htmlFor="order-planned">Planned for (optional)</label>
                  <input id="order-planned" name="plannedFor" type="datetime-local"
                    defaultValue={plannedInput} /></div>
              </div>
              {technicians.isPending && <p role="status">Loading technicians…</p>}
              {technicians.isError && <LoadError message="Technicians could not be loaded." busy={technicians.isFetching} onRetry={() => void technicians.refetch()} />}
              <Button type="submit" className="dispatch-secondary">{busy ? 'Saving…' : 'Save changes'}</Button>
            </fieldset>
          </form>
        </>
      )}
    </section>
  );
}

export function WorkOrdersPage() {
  const [search, setSearch] = useSearchParams();
  const [filter, setFilter] = useState('');
  const query = useDispatchOrders();
  const change = useWorkOrderChange();
  const selection = Number(search.get('order'));
  const items = query.data?.filter((item) => !filter || item.status === filter).sort((a, b) => b.id - a.id);
  const selected = items?.find((item) => item.id === selection) ?? items?.[0];

  useEffect(() => { document.title = 'Work orders | CNC Servis'; }, []);

  return (
    <>
      <header className="screen-title"><h1>Work orders</h1>{__MOCK_API__ && <p className="fleet-source">Sample data</p>}</header>
      <div className="dispatch-filters"><div><label htmlFor="work-order-filter">Filter by status</label>
        <select id="work-order-filter" value={filter} disabled={change.isPending}
          onChange={(event) => { setFilter(event.target.value); change.reset(); }}>
          <option value="">All statuses</option>
          {Object.entries(orderStatuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></div></div>
      {change.isError && <p className="load-error" role="alert">
        {change.error instanceof ApiError && change.error.status === 409 ? 'The order was already updated. Review its latest status.'
          : 'Could not save the work order. Try again.'}
      </p>}
      {change.isSuccess && <div className="dispatch-success" role="status">
        {change.data === 'complete' ? <>Work order completed. <Link to="/">Return to fleet overview</Link></> : 'Work order updated.'}
      </div>}
      {query.isPending && <p className="empty" role="status">Loading work orders…</p>}
      {query.isError && <LoadError busy={query.isFetching} onRetry={() => void query.refetch()}
        message={items ? 'Could not refresh work orders. Showing the last available results.' : 'Could not load work orders.'} />}
      {items?.length === 0 && <div className="empty">
        <p role="status">{filter ? 'No work orders match this filter.' : 'There are no work orders yet.'}</p>
        {filter && <Button type="button" className="dispatch-secondary" disabled={change.isPending}
          onClick={() => { setFilter(''); change.reset(); }}>Clear filter</Button>}
      </div>}
      {selected && (
        <div className="dispatch-layout">
          <div className="machine-panel machine-table-wrap dispatch-list dispatch-order-list" role="region" aria-label="Work order list" tabIndex={0}>
            <table>
              <caption>Work orders</caption>
              <thead><tr>{['Order', 'Machine', 'Technician', 'Status'].map((col) => <th key={col} scope="col">{col}</th>)}</tr></thead>
              <tbody>{items?.map((item) => <tr key={item.id} data-selected={item.id === selected.id}>
                <th scope="row"><button className="dispatch-select-row" type="button" aria-pressed={item.id === selected.id}
                  disabled={change.isPending} onClick={() => { setSearch({ order: String(item.id) }); change.reset(); }}>#{item.id} {item.action_name || item.action_code}</button></th>
                <td>{item.machine_code ?? `#${item.machine_id}`}</td><td>{technicianLabel(item)}</td>
                <td><WorkOrderStatus value={item.status} /></td>
              </tr>)}</tbody>
            </table>
          </div>
          <WorkOrderDetail key={selected.id} order={selected} submit={(command) => change.mutate(command)}
            busy={change.isPending} completed={change.data === 'complete' && change.variables?.id === selected.id} />
        </div>
      )}
    </>
  );
}
