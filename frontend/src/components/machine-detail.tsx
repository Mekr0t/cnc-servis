import { ArrowLeft } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { ApiError } from '@/api/client';
import { useMachine, useMachineLatestReading, useMachineRecommendations, useMachineScenario, useMachineTelemetry, useMachineWorkOrders } from '@/api/machine-detail';
import { isScenario, scenarioLabels, type MachineDetail as Machine, type Prediction, type Scenario } from '@/api/machine-detail-contract';
import { useSession } from '@/api/session';
import { decimal, displayDate, probability, signedContribution } from '@/lib/formats';
import { supportsViewTransitions } from '@/lib/navigation';
import { HDF_DELTA_T_K, HDF_SPINDLE_SPEED_RPM } from '@/lib/telemetry-limits';
import { TOOL_LIFE_MIN } from '@/lib/what-if-limits';
import { DigitalTwin } from '@/twin/digital-twin';
import { highestPriority } from '@/twin/twin-state';
import { LoadError } from './load-error';
import { MachineStatus, Priority, RecommendationRole, RecommendationStatus, StatusBadge, WorkOrderStatus } from './status-badge';
import { MachineTelemetry } from './machine-telemetry';
import { ArchiveMachine, MachineRecordForm } from './machine-management';
import { Button } from './ui/button';

const views = {
  telemetry: 'Telemetry',
  recommendations: 'Recommendations',
  twin: 'Digital twin',
  history: 'Work order history',
} as const;

const modeLabels: Record<string, string> = {
  HDF: 'Heat dissipation (HDF)', PWF: 'Power (PWF)', OSF: 'Overstrain (OSF)', TWF: 'Tool wear (TWF)',
};

const factorLabels: Record<string, { label: string; unit: string }> = {
  delta_t_k: { label: 'Temperature difference', unit: 'K' },
  rotational_speed_rpm: { label: 'Spindle speed', unit: 'rpm' },
  torque_nm: { label: 'Torque', unit: 'Nm' },
  tool_life_remaining_min: { label: 'Remaining tool life', unit: 'min' },
  variant_code: { label: 'Quality variant code', unit: '' },
  tool_wear_min: { label: 'Tool wear', unit: 'min' },
  power_w: { label: 'Power', unit: 'W' },
  strain_min_nm: { label: 'Strain', unit: 'min·Nm' },
  air_temp_k: { label: 'Air temperature', unit: '°C' },
  process_temp_k: { label: 'Process temperature', unit: '°C' },
};

function ScenarioControl({ machine }: { machine: Machine }) {
  const update = useMachineScenario(machine.id);
  const [draft, setDraft] = useState<Scenario | null>(null);
  const { isSuccess, reset } = update;

  useEffect(() => {
    if (!isSuccess) return;
    const timeout = window.setTimeout(reset, 8_000);
    return () => window.clearTimeout(timeout);
  }, [isSuccess, reset]);
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const scenario = new FormData(event.currentTarget).get('scenario');
    if (isScenario(scenario) && scenario !== machine.sim_scenario) {
      update.mutate(scenario, { onSuccess: () => setDraft(null) });
    }
  }
  return (
    <section className="machine-scenario" aria-label="Simulator controls">
      <form onSubmit={submit}>
        <label htmlFor="scenario">Simulator scenario</label>
        <div className="machine-scenario-controls">
          <select id="scenario" name="scenario" value={draft ?? machine.sim_scenario} disabled={update.isPending}
            onChange={(event) => {
              if (isScenario(event.target.value)) setDraft(event.target.value);
              reset();
            }}>
            {Object.entries(scenarioLabels).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </select>
          <Button type="submit" disabled={update.isPending || (draft ?? machine.sim_scenario) === machine.sim_scenario}>
            {update.isPending ? 'Applying…' : 'Apply scenario'}</Button>
        </div>
      </form>
      {update.isError && <p className="load-error" role="alert">Could not change the scenario. Try applying it again.</p>}
      {isSuccess && machine.sim_scenario === update.data.sim_scenario && <p role="status">Scenario applied: {scenarioLabels[update.data.sim_scenario]}.</p>}
    </section>
  );
}

function PredictionPanel({ prediction }: { prediction?: Prediction }) {
  const modes = Object.entries(prediction?.mode_probabilities ?? {}).sort((a, b) => b[1] - a[1]);
  const predictedLife = prediction?.derived.tool_life_remaining_pred_min;
  return (
    <section className="machine-panel machine-prediction" aria-labelledby="latest-prediction">
      <h2 id="latest-prediction">Current prediction</h2>
      {!prediction ? <p>No prediction is available yet.</p> : (
        <>
          <p className="machine-prediction-value">{probability.format(prediction.failure_probability)}</p>
          <p>Failure probability · {probability.format(prediction.threshold)} model threshold</p>
          <p className="record-meta"><StatusBadge tone={prediction.is_failure_predicted ? 'danger' : 'success'}>
            {prediction.is_failure_predicted ? 'Failure predicted' : 'Below threshold'}
          </StatusBadge></p>
          <p className="machine-muted">Generated <time dateTime={prediction.ts}>{displayDate(prediction.ts)}</time></p>
          <h3>Tool life</h3>
          <dl className="machine-pairs">
            <div><dt>Predicted remaining tool life</dt>
              <dd>{predictedLife == null ? '—' : `≈ ${Math.round(predictedLife)} min`}</dd></div>
            <div><dt>Remaining until the {TOOL_LIFE_MIN} min service interval</dt>
              <dd>{Math.max(0, Math.round(prediction.derived.tool_life_remaining_min))} min</dd></div>
          </dl>
          <h3>Failure modes</h3>
          {modes.length === 0 ? <p>No mode probabilities are available.</p> :
            <dl className="machine-pairs">
              {modes.map(([mode, value]) => <div key={mode}><dt>{modeLabels[mode] ?? mode}</dt><dd>{probability.format(value)}</dd></div>)}
            </dl>}
          <h3>Top factors</h3>
          {prediction.is_failure_predicted && prediction.top_factors?.length ? (
            <dl className="machine-pairs">
              {prediction.top_factors.slice(0, 3).map((factor) => {
                const detail = factorLabels[factor.feature];
                const value = detail?.unit === '°C' ? factor.value - 273.15 : factor.value;
                return <div key={factor.feature}>
                  <dt>{detail?.label ?? factor.feature.replaceAll('_', ' ')}</dt>
                  <dd>
                    {decimal.format(value)}{detail?.unit && ` ${detail.unit}`}
                    {factor.feature === 'delta_t_k' && ` / reference ${HDF_DELTA_T_K} K`}
                    {factor.feature === 'rotational_speed_rpm' && ` / reference ${decimal.format(HDF_SPINDLE_SPEED_RPM)} rpm`}
                    <br /><span className="machine-muted">SHAP contribution {signedContribution.format(factor.contribution)}</span>
                  </dd>
                </div>;
              })}
            </dl>
          ) : <p>{!prediction.is_failure_predicted
            ? 'Factors are unavailable below the model threshold.' : 'No factors are available for this prediction.'}</p>}
        </>
      )}
    </section>
  );
}

function TelemetryView({ id }: { id: number }) {
  const query = useMachineTelemetry(id);
  if (query.isPending) return <p className="empty" role="status">Loading telemetry…</p>;
  return (
    <>
      {query.isError && <LoadError busy={query.isFetching} onRetry={() => void query.refetch()}
        message={query.data ? 'Could not refresh telemetry. Showing the last available update.' : 'Could not load telemetry.'} />}
      {query.data && <div className="machine-telemetry">
        <div><MachineTelemetry {...query.data} /></div>
        <PredictionPanel prediction={query.data.predictions.at(-1)} />
      </div>}
    </>
  );
}

function RecommendationsView({ id }: { id: number }) {
  const query = useMachineRecommendations(id);
  const open = query.data?.filter((item) => item.status === 'proposed' || item.status === 'accepted');
  const past = query.data?.filter((item) => item.status !== 'proposed' && item.status !== 'accepted');
  if (query.isPending) return <p className="empty" role="status">Loading recommendations…</p>;
  return (
    <section className="machine-panel">
      <h2>Machine recommendations</h2>
      {query.isError && <LoadError busy={query.isFetching} onRetry={() => void query.refetch()}
        message={query.data ? 'Could not refresh recommendations.' : 'Could not load recommendations.'} />}
      {query.data?.length === 0 && <p>No recommendations for this machine.</p>}
      {[{ title: 'Open recommendations', items: open }, { title: 'Past recommendations', items: past }]
        .map(({ title, items }) => items && items.length > 0 && <section key={title}>
          <h3>{title}</h3>
          <ul className="machine-recommendations">
            {items.map((item) => <li key={item.id}>
              <h4>{item.action_name || item.action_code}</h4>
              <p className="record-meta">
                <RecommendationRole isPrimary={item.is_primary} />
                <Priority value={item.priority} /><RecommendationStatus value={item.status} />
              </p>
              <p>{item.rationale}</p>
            </li>)}
          </ul>
        </section>)}
    </section>
  );
}

function HistoryView({ id }: { id: number }) {
  const query = useMachineWorkOrders(id);
  if (query.isPending) return <p className="empty" role="status">Loading work order history…</p>;
  const orders = query.data?.slice().sort((a, b) => {
    const orderDate = (order: typeof a) => Date.parse(order.completed_at ?? order.planned_for ?? '') || 0;
    return orderDate(b) - orderDate(a) || b.id - a.id;
  });
  return (
    <section className="machine-panel" aria-labelledby="history-heading">
      <h2 id="history-heading">Work order history</h2>
      {query.isError && <LoadError busy={query.isFetching} onRetry={() => void query.refetch()}
        message={query.data ? 'Could not refresh work order history.' : 'Could not load work order history.'} />}
      {orders?.length === 0 && <p>No work orders for this machine.</p>}
      {orders && orders.length > 0 && (
        <div className="machine-table-wrap" role="region" aria-label="Work orders" tabIndex={0}>
          <table>
            <caption>Work orders for this machine</caption>
            <thead><tr>{['Order', 'Action', 'Priority', 'Status', 'Technician', 'Planned for', 'Completed'].map((title) =>
              <th key={title} scope="col">{title}</th>)}</tr></thead>
            <tbody>{orders.map((order) => <tr key={order.id}>
              <th scope="row">{order.id}</th><td>{order.action_name || order.action_code}</td><td><Priority value={order.priority} /></td>
              <td><WorkOrderStatus value={order.status} /></td><td>{order.technician_name ?? (order.technician_id == null ? 'Unassigned' : `Technician #${order.technician_id}`)}</td>
              <td>{displayDate(order.planned_for)}</td><td>{displayDate(order.completed_at)}</td>
            </tr>)}</tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function TwinView({ machine }: { machine: Machine }) {
  const reading = useMachineLatestReading(machine.id);
  const recommendations = useMachineRecommendations(machine.id);
  const open = recommendations.data?.filter((item) => item.status === 'proposed' || item.status === 'accepted');
  const priority = open && highestPriority(open);
  if (!reading.data) {
    return <section className="machine-panel" aria-labelledby="twin-empty">
      <h2 id="twin-empty">Digital twin</h2>
      {reading.isPending ? <p className="empty" role="status">Loading the latest reading…</p>
        : reading.isError ? <LoadError busy={reading.isFetching} onRetry={() => void reading.refetch()}
          message="Could not load the latest reading." />
        : <p className="empty">The digital twin needs a sensor reading.</p>}
    </section>;
  }
  return <>
    {reading.isError && <LoadError busy={reading.isFetching} onRetry={() => void reading.refetch()}
      message="Could not refresh the digital twin. Showing the last available reading." />}
    {recommendations.isError && <LoadError busy={recommendations.isFetching} onRetry={() => void recommendations.refetch()}
      message={recommendations.data ? 'Could not refresh recommendation priority.' : 'Could not load recommendation priority.'} />}
    <DigitalTwin title="Digital twin" machineModel={machine.model}
      reading={reading.data} priority={priority} toolChanges={machine.tool_change_seq}
      readingLabel={`Latest reading ${displayDate(reading.data.ts)}`}
      spindleAvailable={machine.status !== 'offline' && machine.status !== 'maintenance'} />
  </>;
}

function MachineContent({ id }: { id: number }) {
  const machine = useMachine(id);
  const isAdmin = useSession().data?.session?.account.role === 'admin';
  const [recordAction, setRecordAction] = useState<'edit' | 'archive' | null>(null);
  const [saved, setSaved] = useState(false);
  const [search] = useSearchParams();
  const view = search.get('view') ?? 'telemetry';
  const active = Object.hasOwn(views, view) ? view : 'telemetry';
  const title = machine.data?.code ?? 'Machine detail';

  useEffect(() => { document.title = `${title} | CNC Servis`; }, [title]);

  if (machine.isPending) return <p className="empty" role="status">Loading machine…</p>;
  if (!machine.data) {
    if (machine.error instanceof ApiError && machine.error.status === 404) return <MachineNotFound />;
    return <LoadError message="Could not load this machine." busy={machine.isFetching} onRetry={() => void machine.refetch()} />;
  }
  const archived = Boolean(machine.data.archived_at);
  const canManage = isAdmin && !archived;
  return (
    <>
      <header className="screen-title machine-heading">
        <div>
          <h1>{machine.data.code}</h1>
          <p>{machine.data.name} · {machine.data.model}</p>
          <p className="record-meta">{machine.data.customer_name} {archived
            ? <StatusBadge tone="neutral">Archived</StatusBadge> : <MachineStatus value={machine.data.status} />}</p>
          {__MOCK_API__ && <p className="fleet-source">Sample data</p>}
        </div>
        {!archived && <ScenarioControl machine={machine.data} />}
      </header>
      {canManage && !recordAction && <div className="record-actions mt-4">
        <Button type="button" onClick={() => { setSaved(false); setRecordAction('edit'); }}>Edit machine</Button>
        <Button type="button" onClick={() => { setSaved(false); setRecordAction('archive'); }}>Archive machine</Button>
      </div>}
      {canManage && recordAction === 'edit' && <MachineRecordForm machine={machine.data} onSaved={() => {
        setSaved(true);
        setRecordAction(null);
      }} onCancel={() => setRecordAction(null)} />}
      {canManage && recordAction === 'archive' && <ArchiveMachine machine={machine.data}
        onCancel={() => setRecordAction(null)} onArchived={() => setRecordAction(null)} />}
      {saved && <p className="empty" role="status">Machine updated.</p>}
      {archived && <p className="empty">Archived machines keep their history and no longer receive readings.</p>}
      {machine.isError && <LoadError message="Could not refresh this machine. Showing the last available status."
        busy={machine.isFetching} onRetry={() => void machine.refetch()} />}
      <nav className="machine-views" aria-label="Machine sections">
        {Object.entries(views).map(([key, label]) => (
          <Link key={key} to={key === 'telemetry' ? '.' : `?view=${key}`} viewTransition={supportsViewTransitions && key !== active}
            aria-current={key === active ? 'page' : undefined}>{label}</Link>
        ))}
      </nav>
      {active === 'telemetry' && <TelemetryView id={id} />}
      {active === 'recommendations' && <RecommendationsView id={id} />}
      {active === 'history' && <HistoryView id={id} />}
      {active === 'twin' && <TwinView machine={machine.data} />}
    </>
  );
}

function MachineNotFound() {
  useEffect(() => { document.title = 'Machine not found | CNC Servis'; }, []);
  return <section className="machine-panel"><h1>Machine not found</h1><p>Choose a machine from the fleet overview.</p></section>;
}

export function MachineDetail() {
  const { id } = useParams();
  const machineId = Number(id);
  const valid = id !== undefined && /^[1-9]\d*$/.test(id) && Number.isSafeInteger(machineId);
  return (
    <>
      <Link className="back" to="/" viewTransition={supportsViewTransitions}>
        <ArrowLeft aria-hidden="true" size={16} /> Fleet overview
      </Link>
      {valid ? <MachineContent key={id} id={machineId} /> : <MachineNotFound />}
    </>
  );
}
