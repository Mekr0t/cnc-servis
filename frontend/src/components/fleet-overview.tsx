import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { supportsViewTransitions } from '@/lib/navigation';
import { machineStatusOrder, statusLabels, useFleet, type FleetSnapshot, type Machine } from '@/api/fleet';
import { useSession } from '@/api/session';
import { euros, probability, wholeNumber as count } from '@/lib/formats';
import { LoadError } from './load-error';
import { ArchivedMachines, MachineRecordForm } from './machine-management';
import { MachineStatus, Priority } from './status-badge';
import { Button } from './ui/button';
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
    { label: 'Expected loss', value: euros.format(metrics.expected_loss_eur), detail: 'Open recommendations' },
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
        viewTransition={supportsViewTransitions}
        aria-labelledby={`machine-title-${machine.id} machine-link-${machine.id}`}>
        <h3 id={`machine-title-${machine.id}`}>{machine.code}</h3>
        <p>{machine.customer_name}</p>
        <div className="fleet-card-status">
          <MachineStatus value={machine.status} />
          {recommendation && <Priority value={recommendation.priority} />}
        </div>
        <p className="fleet-probability">{prediction
          ? <><strong>{probability.format(prediction.failure_probability)}</strong> failure probability</> : 'No prediction yet'}</p>
        <p>{recommendation?.action_name ?? 'No open recommendation'}</p>
        <span className="fleet-card-link" id={`machine-link-${machine.id}`}>Open machine details</span>
      </Link>
    </li>
  );
}

export function FleetOverview() {
  const fleet = useFleet();
  const isAdmin = useSession().data?.session?.account.role === 'admin';
  const [adding, setAdding] = useState(false);
  const [registered, setRegistered] = useState(false);
  useEffect(() => { document.title = 'Fleet overview | CNC Servis'; }, []);

  const machines = fleet.data?.machines.slice().sort((a, b) =>
    machineStatusOrder.indexOf(a.status) - machineStatusOrder.indexOf(b.status)
    || a.code.localeCompare(b.code, 'en-GB'));
  const lastUpdated = fleet.data ? new Date(fleet.dataUpdatedAt) : null;

  return (
    <>
      <header className="screen-title">
        <div className="machine-heading">
          <h1>Fleet overview</h1>
          {isAdmin && !adding && <Button type="button" onClick={() => {
            setRegistered(false);
            setAdding(true);
          }}>Add machine</Button>}
        </div>
        {__MOCK_API__ && <p className="fleet-source">Sample data</p>}
      </header>
      {isAdmin && adding && <MachineRecordForm onSaved={() => {
        setAdding(false);
        setRegistered(true);
      }} onCancel={() => setAdding(false)} />}
      {registered && <p className="empty" role="status">Machine registered.</p>}
      {fleet.isPending && <p className="empty" role="status">Loading fleet data…</p>}
      {fleet.isError && <LoadError busy={fleet.isFetching} onRetry={() => void fleet.refetch()}
        message={fleet.data ? 'Could not refresh fleet data. Showing the last available update.' : 'Could not load fleet data.'} />}
      {fleet.data && <FleetMetrics metrics={fleet.data.metrics} />}
      {machines && (
        <section aria-labelledby="machines-heading">
          <div className="fleet-section-header">
            <h2 id="machines-heading">Machines</h2>
            {lastUpdated && <p>Last updated <time dateTime={lastUpdated.toISOString()}>{time.format(lastUpdated)}</time></p>}
          </div>
          {machines.length === 0
            ? <p className="empty">There are no machines in this fleet yet.</p>
            : <ul className="fleet-machines">{machines.map((machine) => <MachineCard key={machine.id} machine={machine} />)}</ul>}
        </section>
      )}
      {!__MOCK_API__ && <ArchivedMachines />}
    </>
  );
}
