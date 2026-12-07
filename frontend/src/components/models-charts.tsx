import { useId, useMemo, useState, type ReactNode } from 'react';
import type { DatasetAnalysis, PrecisionRecallCurve } from '@/api/models';
import { probability, wholeNumber as count } from '@/lib/formats';

const rpmFormat = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 0 });
const torqueFormat = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });
const modes: Record<string, string> = {
  no_failure: 'No failure', hdf: 'HDF', pwf: 'PWF', osf: 'OSF', twf: 'TWF',
  rnf: 'RNF', multiple: 'Multiple modes', none: 'Failure without mode',
};

const frame = { width: 414, height: 236, left: 52, right: 394, top: 16, bottom: 188 };
const steps = [0, 0.25, 0.5, 0.75, 1];
type Scale = { min: number; max: number; label: string; format: (value: number) => string };
type Project = (x: number, y: number) => [number, number];

function Plot({ x, y, children }: { x: Scale; y: Scale; children: (project: Project) => ReactNode }) {
  const clip = useId();
  const project: Project = (horizontal, vertical) => [
    frame.left + (horizontal - x.min) / (x.max - x.min) * (frame.right - frame.left),
    frame.bottom - (vertical - y.min) / (y.max - y.min) * (frame.bottom - frame.top),
  ];
  return (
    <svg className="models-plot" viewBox={`0 0 ${frame.width} ${frame.height}`} aria-hidden="true">
      <defs><clipPath id={clip}><rect x={frame.left} y={frame.top}
        width={frame.right - frame.left} height={frame.bottom - frame.top} /></clipPath></defs>
      {steps.map((step) => {
        const a = x.min + step * (x.max - x.min);
        const b = y.min + step * (y.max - y.min);
        const [px, py] = project(a, b);
        return <g key={step}>
          <line className="models-gridline" x1={frame.left} x2={frame.right} y1={py} y2={py} />
          <text x={frame.left - 7} y={py + 4} textAnchor="end">{y.format(b)}</text>
          <text x={px} y={frame.bottom + 18} textAnchor="middle">{x.format(a)}</text>
        </g>;
      })}
      <path className="models-axis" d={`M${frame.left},${frame.top}V${frame.bottom}H${frame.right}`} />
      <g clipPath={`url(#${clip})`}>{children(project)}</g>
      <text className="models-axis-label" x={(frame.left + frame.right) / 2} y={frame.height - 4} textAnchor="middle">{x.label}</text>
      <text className="models-axis-label" x="13" y={(frame.top + frame.bottom) / 2}
        transform={`rotate(-90 13 ${(frame.top + frame.bottom) / 2})`} textAnchor="middle">{y.label}</text>
    </svg>
  );
}

function linePath<T>(points: readonly T[], project: (point: T) => [number, number]): string {
  return points.map((point, index) => {
    const [x, y] = project(point);
    return `${index === 0 ? 'M' : 'L'}${x.toFixed(2)},${y.toFixed(2)}`;
  }).join(' ');
}

export function FailureCounts({ analysis }: { analysis: DatasetAnalysis }) {
  const entries = [{ label: 'All failures', count: analysis.summary.failure_count, key: 'all' },
    ...analysis.class_distribution.modes.map((mode) => ({ ...mode, key: mode.mode }))];
  const max = Math.max(1, ...entries.map((row) => row.count));
  return (
    <figure className="models-figure">
      <figcaption>Failure and failure-mode counts</figcaption>
      <ul className="models-bars">{entries.map((entry) => (
        <li key={entry.key}>
          <span>{entry.label}</span>
          <span className="models-bar" aria-hidden="true"><span style={{ width: entry.count / max * 100 + '%' }} /></span>
          <strong>{count.format(entry.count)}</strong>
        </li>
      ))}</ul>
      <p className="machine-muted">A failure can have multiple modes. The random failure label (RNF) is shown for dataset review.</p>
    </figure>
  );
}

export function SpeedTorque({ analysis }: { analysis: DatasetAnalysis }) {
  const { points, isolines } = analysis.speed_torque;
  const labels = useMemo(() => [...new Set(points.map((point) => point.mode))], [points]);
  const [mode, setMode] = useState('');
  const [tableOpen, setTableOpen] = useState(false);
  const [page, setPage] = useState(0);
  const pageSize = 25;
  const filtered = useMemo(() => mode ? points.filter((point) => point.mode === mode) : points, [mode, points]);
  const bounds = useMemo(() => points.reduce((extents, point) => ({
    minRpm: Math.min(extents.minRpm, point.rpm), maxRpm: Math.max(extents.maxRpm, point.rpm),
    maxTorque: Math.max(extents.maxTorque, point.torque),
  }), { minRpm: Infinity, maxRpm: -Infinity, maxTorque: 0 }), [points]);
  const groups = useMemo(() => labels.map((key) => ({ key, points: points.filter((point) => point.mode === key) })), [labels, points]);
  const currentPage = Math.min(page, Math.max(0, Math.ceil(filtered.length / pageSize) - 1));
  const color = (key: string) => analysis.mode_colors[key] ?? '#50636a';

  return (
    <figure className="models-figure">
      <figcaption>Spindle speed versus torque</figcaption>
      {!points.length ? <p className="machine-muted">No speed and torque points are available.</p> : <>
        <div className="machine-scenario models-mode-filter">
          <label htmlFor="models-mode">Failure mode</label>
          <select id="models-mode" value={mode} onChange={(event) => {
            setMode(event.currentTarget.value);
            setPage(0);
          }}>
            <option value="">All modes</option>
            {labels.map((key) => <option value={key} key={key}>{modes[key] ?? key}</option>)}
          </select>
        </div>
        <Plot x={{ min: bounds.minRpm - 25, max: bounds.maxRpm + 25, label: 'Spindle speed (rpm)', format: rpmFormat.format }}
          y={{ min: 0, max: Math.max(1, Math.ceil(bounds.maxTorque / 4) * 4), label: 'Torque (Nm)', format: rpmFormat.format }}>
          {(project) => <>
            {groups.filter((group) => !mode || mode === group.key).map((group) => (
              <path key={group.key} fill="none" stroke={color(group.key)} strokeWidth={group.key === 'no_failure' ? 2 : 3.5}
                strokeLinecap="round" opacity={group.key === 'no_failure' ? 0.55 : 0.82}
                d={group.points.map(({ rpm, torque }) => {
                  const [x, y] = project(rpm, torque);
                  return `M${x.toFixed(2)},${y.toFixed(2)}h.01`;
                }).join(' ')} />
            ))}
            {isolines.map((line) => <path key={line.power_w} className="models-reference"
              d={linePath(line.points, (point) => project(point.rpm, point.torque))} />)}
          </>}
        </Plot>
        <p className="machine-muted">{count.format(filtered.length)} sampled readings.
          {isolines.length > 0 && ' Dashed lines mark ' + isolines.map((line) => count.format(line.power_w) + ' W').join(' and ') + '.'}</p>
        <ul className="models-legend">{labels.map((key) => <li key={key}>
          <span aria-hidden="true" style={{ backgroundColor: color(key) }} />{modes[key] ?? key}
        </li>)}</ul>
        <details className="models-chart-data" onToggle={(event) => setTableOpen(event.currentTarget.open)}>
          <summary>View speed and torque data</summary>
          {tableOpen && <>
            <div className="machine-table-wrap" role="region" aria-label="Speed and torque measurements" tabIndex={0}>
              <table>
                <caption>Speed and torque measurements</caption>
                <thead><tr><th scope="col">Speed (rpm)</th><th scope="col">Torque (Nm)</th><th scope="col">Mode</th></tr></thead>
                <tbody>{filtered.slice(currentPage * pageSize, (currentPage + 1) * pageSize).map((point, index) => (
                  <tr key={index}><td>{count.format(point.rpm)}</td><td>{torqueFormat.format(point.torque)}</td>
                    <td>{modes[point.mode] ?? point.mode}</td></tr>
                ))}</tbody>
              </table>
            </div>
            {filtered.length > pageSize && <div className="models-pagination">
              <button type="button" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>Previous</button>
              <span role="status">{currentPage * pageSize + 1}–{Math.min((currentPage + 1) * pageSize, filtered.length)} of {count.format(filtered.length)}</span>
              <button type="button" disabled={(currentPage + 1) * pageSize >= filtered.length} onClick={() => setPage(currentPage + 1)}>Next</button>
            </div>}
          </>}
        </details>
      </>}
    </figure>
  );
}

type OperatingPoint = { recall: number; precision: number; threshold: number };
export function PrecisionRecall({ curve, operating, baseline, evaluation }: {
  curve: PrecisionRecallCurve; operating: OperatingPoint; baseline: number | undefined; evaluation: string;
}) {
  const points = curve.recall.map((recall, index) => ({ recall, precision: curve.precision[index] }));
  return (
    <figure className="models-figure">
      <figcaption>Precision–recall curve</figcaption>
      <p className="machine-muted">{evaluation}</p>
      {points.length < 2 ? <p className="machine-muted">Curve points are unavailable for this model.</p> : <>
        <Plot x={{ min: 0, max: 1, label: 'Recall', format: probability.format }}
          y={{ min: 0, max: 1, label: 'Precision', format: probability.format }}>
          {(project) => {
            const [x, y] = project(operating.recall, operating.precision);
            return <>
              {baseline !== undefined && <path className="models-reference"
                d={linePath([0, 1], (recall) => project(recall, baseline))} />}
              <path className="models-pr-line" d={linePath(points, (point) => project(point.recall, point.precision))} />
              <circle className="models-operating-point" cx={x} cy={y} r={5} />
            </>;
          }}
        </Plot>
        <p>At a {probability.format(operating.threshold)} threshold: {probability.format(operating.precision)} precision,
          {' '}{probability.format(operating.recall)} recall.</p>
        {baseline !== undefined && <p className="machine-muted">Dashed line: {probability.format(baseline)} no-skill baseline (test-set prevalence).</p>}
        <details className="models-chart-data">
          <summary>View precision and recall data</summary>
          <div className="machine-table-wrap" role="region" aria-label="Precision and recall data" tabIndex={0}>
            <table>
              <caption>Curve points on the held-out test set</caption>
              <thead><tr><th scope="col">Recall</th><th scope="col">Precision</th></tr></thead>
              <tbody>{points.map((point, index) => <tr key={index}><td>{probability.format(point.recall)}</td>
                <td>{probability.format(point.precision)}</td></tr>)}</tbody>
            </table>
          </div>
        </details>
      </>}
    </figure>
  );
}
