import { useEffect } from 'react';
import { Link } from 'react-router-dom';
import { machineStatusOrder, statusLabels, useFleet, type FleetSnapshot, type Machine } from '@/api/fleet';
import { Button } from './ui/button';

const count = new Intl.NumberFormat('en-GB');
const euros = new Intl.NumberFormat('en-GB', { style: 'currency', currency: 'EUR' });
const percent = new Intl.NumberFormat('en-GB', { style: 'percent', maximumFractionDigits: 1 });
const time = new Intl.DateTimeFormat('en-GB', { timeStyle: 'medium' });

function FleetMetrics({ metrics }: { metrics: FleetSnapshot['metrics'] }) {
  const { machine_counts_by_status: statuses, open_recommendations_by_priority: priorities } = metrics;
  const total = machineStatusOrder.reduce((sum, status) => sum + statuses[status], 0);
  const tiles = [
    { label: 'Machines by status', value: count.format(total),
      detail: machineStatusOrder.filter((status) => statuses[status] > 0)
        .map((status) => `${count.format(statuses[status])} ${statusLabels[status]}`).join(' / ') },
    { label: 'Open P1 and P2', value: count.format(priorities.P1 + priorities.P2),
      detail: `${count.format(priorities.P1)} P1 / ${count.format(priorities.P2)} P2` },
    { label: 'Expected loss', value: euros.format(metrics.risk_eur), detail: 'Open recommendations' },
    { label: 'Avoided loss', value: euros.format(metrics.avoided_loss_eur), detail: 'Completed recommendations' },
  ];
  return (
    <dl className="fleet-metrics" aria-label="Fleet indicators">
      {tiles.map(({ label, value, detail }) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd className="fleet-metric-value">{value}</dd>
          {detail && <dd>{detail}</dd>}
        </div>
      ))}
    </dl>
  );
}

function MachineCard({ machine }: { machine: Machine }) {
  const prediction = machine.latest_prediction;
  const recommendation = machine.primary_recommendation;
  return (
    <li>
      <Link to={`/machines/${machine.id}`} className="fleet-card" data-status={machine.status}
        aria-labelledby={`machine-title-${machine.id} machine-link-${machine.id}`}>
        <h3 id={`machine-title-${machine.id}`}>{machine.code}</h3>
        <p>{machine.customer_name}</p>
        <div className="fleet-card-status">
          <span>{statusLabels[machine.status]}{recommendation && ` / ${recommendation.priority}`}</span>
          <span>{prediction ? `${percent.format(prediction.failure_probability)} failure risk` : 'No prediction'}</span>
        </div>
        <p>{recommendation?.action_name ?? 'No open recommendation'}</p>
        <span className="fleet-card-link" id={`machine-link-${machine.id}`}>Open machine details</span>
      </Link>
    </li>
  );
}

export function FleetOverview() {
  const fleet = useFleet();
  useEffect(() => { document.title = 'Fleet overview | CNC Servis'; }, []);

  const machines = fleet.data?.machines.slice().sort((a, b) =>
    machineStatusOrder.indexOf(a.status) - machineStatusOrder.indexOf(b.status)
    || a.code.localeCompare(b.code, 'en-GB'));
  const lastUpdated = fleet.data ? new Date(fleet.dataUpdatedAt) : null;

  return (
    <>
      <header className="screen-title">
        <h1>Fleet overview</h1>
        {__MOCK_API__ && <p className="fleet-source">Sample data</p>}
      </header>
      {fleet.isPending && <p className="empty" role="status">Loading fleet data…</p>}
      {fleet.isError && (
        <div className="fleet-error">
          <p role="alert">
            {fleet.data ? 'Could not refresh fleet data. Showing the last available update.' : 'Could not load fleet data.'}
          </p>
          <Button type="button" onClick={() => void fleet.refetch()} disabled={fleet.isFetching}>
            {fleet.isFetching ? 'Retrying…' : 'Retry'}
          </Button>
        </div>
      )}
      {fleet.data && <FleetMetrics metrics={fleet.data.metrics} />}
      {machines && (
        <section aria-labelledby="machines-heading">
          <div className="fleet-section-header">
            <h2 id="machines-heading">Machines</h2>
            {lastUpdated && <p>Last updated <time dateTime={lastUpdated.toISOString()}>{time.format(lastUpdated)}</time></p>}
          </div>
          {machines.length === 0
            ? <p className="empty">No machines to display.</p>
            : <ul className="fleet-machines">{machines.map((machine) => <MachineCard key={machine.id} machine={machine} />)}</ul>}
        </section>
      )}
    </>
  );
}
