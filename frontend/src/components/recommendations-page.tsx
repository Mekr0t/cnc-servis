import { useEffect, useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { type Decision, type DispatchRecommendation, priorityLabels, recommendationStatuses } from '@/api/dispatch-contract';
import { useDispatchRecommendations, useRecommendationDecision, useTechnicians } from '@/api/dispatch';
import { decimal, displayDate, euros, formDate, optionalId } from '@/lib/dispatch-format';
import { DispatchError, Priority, TechnicianField } from './dispatch-shared';
import { Button } from './ui/button';

function RecommendationDetail({ item, submit, busy, decided }: {
  item: DispatchRecommendation; submit: (decision: Decision) => void; busy: boolean; decided: boolean;
}) {
  const [noteError, setNoteError] = useState(false);
  const editable = item.status === 'proposed' && !decided;
  const technicians = useTechnicians(editable);

  function accept(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const technician_id = optionalId(data.get('technician'));
    const planned_for = formDate(data, 'plannedFor');
    const note = String(data.get('note') ?? '').trim();
    submit({ kind: 'accept', id: item.id, input: { technician_id, planned_for, note: note || undefined } });
  }

  function reject(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const note = String(new FormData(event.currentTarget).get('note') ?? '').trim();
    if (!note) {
      setNoteError(true);
      event.currentTarget.querySelector('textarea')?.focus();
      return;
    }
    setNoteError(false);
    submit({ kind: 'reject', id: item.id, input: { note } });
  }

  return (
    <section className="machine-panel dispatch-detail" aria-labelledby="recommendation-title">
      <h2 id="recommendation-title">{item.action_name || item.action_code}</h2>
      <p className="machine-muted"><Link to={`/machines/${item.machine_id}`}>{item.machine_code ?? `Machine #${item.machine_id}`}</Link>
        {' '}/ <Priority value={item.priority} /> / {recommendationStatuses[item.status]}</p>
      <p className="dispatch-rationale">{item.rationale}</p>
      <dl className="dispatch-factors">
        <div><dt>Expected loss</dt><dd>{euros.format(item.risk_eur)}</dd></div>
        <div><dt>Action cost</dt><dd>{euros.format(item.action_cost_eur)}</dd></div>
        <div><dt>Net benefit</dt><dd>{euros.format(item.net_benefit_eur)}</dd></div>
        <div><dt>Deadline</dt><dd>{displayDate(item.deadline_at)}</dd></div>
        {item.factors?.downtime_hours !== undefined && <div><dt>Estimated downtime</dt><dd>{decimal.format(item.factors.downtime_hours)} h</dd></div>}
        {item.factors?.criticality !== undefined && <div><dt>Machine criticality</dt><dd>{item.factors.criticality}</dd></div>}
      </dl>
      {item.decision_note && <p className="dispatch-rationale"><strong>Decision note</strong> {item.decision_note}</p>}
      {editable && (
        <>
          <form onSubmit={accept} className="dispatch-form" aria-label="Accept recommendation">
            <fieldset disabled={busy}>
              <legend>Assign work</legend>
              <div className="dispatch-form-grid">
                <TechnicianField id="recommendation-tech" items={technicians.data} unavailable={technicians.isPending || technicians.isError} />
                <div><label htmlFor="recommendation-date">Planned for (optional)</label>
                  <input id="recommendation-date" type="datetime-local" name="plannedFor" /></div>
              </div>
              <label htmlFor="recommendation-accept-note">Acceptance note (optional)</label>
              <textarea id="recommendation-accept-note" name="note" rows={2} />
              {technicians.isPending && <p role="status">Loading technicians…</p>}
              {technicians.isError && <DispatchError message="Technicians could not be loaded." busy={technicians.isFetching} onRetry={() => void technicians.refetch()} />}
              <Button type="submit">{busy ? 'Saving…' : 'Accept and create order'}</Button>
            </fieldset>
          </form>
          <form onSubmit={reject} className="dispatch-form" aria-label="Reject recommendation">
            <fieldset disabled={busy}>
              <legend>Reject</legend>
              <label htmlFor="recommendation-note">Rejection note (required)</label>
              <textarea id="recommendation-note" name="note" rows={2} required aria-invalid={noteError}
                aria-describedby={noteError ? 'rejection-note-error' : undefined} onChange={() => setNoteError(false)} />
              {noteError && <p id="rejection-note-error" role="alert">Enter a reason for rejection.</p>}
              <Button type="submit" className="dispatch-secondary">Reject recommendation</Button>
            </fieldset>
          </form>
        </>
      )}
    </section>
  );
}

export function RecommendationsPage() {
  const [priority, setPriority] = useState('');
  const [status, setStatus] = useState('proposed');
  const [selection, setSelection] = useState<number>();
  const query = useDispatchRecommendations(priority, status);
  const decision = useRecommendationDecision();
  const items = query.data?.slice().sort((a, b) => a.priority.localeCompare(b.priority)
    || (a.deadline_at === null ? Infinity : Date.parse(a.deadline_at))
    - (b.deadline_at === null ? Infinity : Date.parse(b.deadline_at)) || a.id - b.id);
  const selected = items?.find((item) => item.id === selection) ?? items?.[0];

  useEffect(() => { document.title = 'Recommendations | CNC Servis'; }, []);

  return (
    <>
      <header className="screen-title"><h1>Recommendations</h1>{__MOCK_API__ && <p className="fleet-source">Sample data</p>}</header>
      <div className="dispatch-filters" aria-label="Recommendation filters">
        <div><label htmlFor="recommendation-priority">Priority</label>
          <select id="recommendation-priority" value={priority} disabled={decision.isPending}
            onChange={(event) => { setPriority(event.target.value); decision.reset(); }}>
            <option value="">All priorities</option>
            {Object.entries(priorityLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></div>
        <div><label htmlFor="recommendation-status">Status</label>
          <select id="recommendation-status" value={status} disabled={decision.isPending}
            onChange={(event) => { setStatus(event.target.value); decision.reset(); }}>
            <option value="">All statuses</option>
            {Object.entries(recommendationStatuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></div>
      </div>
      {decision.isError && <p className="fleet-error" role="alert">
        {decision.error instanceof ApiError && decision.error.status === 409
          ? 'This recommendation was already updated. Review its latest status.'
          : 'Could not save your decision. Review the details and try again.'}
      </p>}
      {decision.data && <div className="dispatch-success" role="status">
        {decision.data.kind === 'accept' ? <>Work order created. <Link to={decision.data.orderId
          ? `/work-orders?order=${decision.data.orderId}` : '/work-orders'}>Open work order</Link></> : 'Recommendation rejected.'}
      </div>}
      {query.isPending && <p className="empty" role="status">Loading recommendations…</p>}
      {query.isError && <DispatchError busy={query.isFetching} onRetry={() => void query.refetch()}
        message={items ? 'Could not refresh recommendations. Showing the last available results.' : 'Could not load recommendations.'} />}
      {items?.length === 0 && <p className="empty">No recommendations match these filters.</p>}
      {selected && (
        <div className="dispatch-layout">
          <div className="machine-panel machine-table-wrap" role="region" aria-label="Recommendation list" tabIndex={0}>
            <table>
              <caption>Recommendations</caption>
              <thead><tr>{['Machine', 'Action', 'Priority', 'Status'].map((col) => <th key={col} scope="col">{col}</th>)}</tr></thead>
              <tbody>{items?.map((item) => <tr key={item.id} data-selected={item.id === selected.id}>
                <th scope="row">{item.machine_code ?? `#${item.machine_id}`}</th>
                <td><button className="dispatch-select-row" type="button" aria-pressed={item.id === selected.id}
                  disabled={decision.isPending} onClick={() => { setSelection(item.id); decision.reset(); }}>{item.action_name || item.action_code}</button></td>
                <td><Priority value={item.priority} /></td><td>{recommendationStatuses[item.status]}</td>
              </tr>)}</tbody>
            </table>
          </div>
          <RecommendationDetail key={selected.id} item={selected} submit={(command) => decision.mutate(command)}
            busy={decision.isPending} decided={decision.isSuccess && decision.variables?.id === selected.id} />
        </div>
      )}
    </>
  );
}
