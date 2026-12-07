import { useEffect } from 'react';
import { useActionCatalog } from '@/api/actions';
import {
  actionTypeLabel, actionTypeRank, applicabilityText, effectivenessEntries, isFallback, type ActionOut,
} from '@/lib/actions-format';
import { euros, oneDecimal } from '@/lib/formats';
import { LoadError } from './load-error';

const hours = (value: number) => `${oneDecimal.format(value)} h`;

function Effectiveness({ action }: { action: ActionOut }) {
  const entries = effectivenessEntries(action.effectiveness);
  if (entries.length) return <ul className="action-modes">{entries.map((entry) => <li key={entry}>{entry}</li>)}</ul>;
  return <span className="machine-muted">{isFallback(action) ? 'Fallback when nothing else pays off' : 'No failure mode reduced'}</span>;
}

function ActionTypeGroup({ type, actions }: { type: string; actions: ActionOut[] }) {
  const titleId = `action-type-${type}`;
  return (
    <section className="machine-panel" aria-labelledby={titleId}>
      <h2 id={titleId}>{actionTypeLabel(type)}</h2>
      <div className="machine-table-wrap action-table" role="region" aria-labelledby={titleId} tabIndex={0}>
        <table>
          <thead><tr>{['Action', 'Parts cost', 'Labor', 'Downtime', 'Productivity loss', 'Risk reduction', 'Applies when']
            .map((column) => <th scope="col" key={column}>{column}</th>)}</tr></thead>
          <tbody>{actions.map((action) => (
            <tr key={action.code} data-inactive={!action.active}>
              <th scope="row">
                {action.name}{!action.active && <span className="models-selected">Inactive</span>}
                <span className="action-code">{action.code}</span>
                <span className="action-description">{action.description}</span>
              </th>
              <td>{euros.format(action.parts_cost_eur)}</td>
              <td>{hours(action.labor_hours)}</td>
              <td>{hours(action.downtime_hours)}</td>
              <td>{hours(action.productivity_loss_hours)}</td>
              <td><Effectiveness action={action} /></td>
              <td>{applicabilityText(action.applicability)}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </section>
  );
}

export function ActionsPage() {
  useEffect(() => { document.title = 'Action catalog | CNC Servis'; }, []);
  const query = useActionCatalog();
  const actions = query.data;
  const types = actions ? [...new Set(actions.map((action) => action.action_type))]
    .sort((a, b) => actionTypeRank(a) - actionTypeRank(b) || a.localeCompare(b)) : [];
  return <>
    <header className="screen-title models-heading">
      <h1>Action catalog</h1>
      <p className="machine-muted">The recommendation engine chooses from these maintenance actions by risk, cost, time and priority.
        Labor is shown in hours because the labor rate is not part of the catalog.</p>
      {__MOCK_API__ && <p className="fleet-source">Sample catalog</p>}
    </header>
    {query.isPending && <p className="empty" role="status">Loading action catalog…</p>}
    {query.isError && <LoadError message="Could not load the action catalog." busy={query.isFetching} onRetry={() => void query.refetch()} />}
    {actions && (actions.length === 0 ? <p className="empty">The catalog contains no actions.</p>
      : types.map((type) => <ActionTypeGroup key={type} type={type} actions={actions.filter((action) => action.action_type === type)} />))}
  </>;
}
