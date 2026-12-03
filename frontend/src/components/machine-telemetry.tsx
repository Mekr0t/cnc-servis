import { useState } from 'react';
import { Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { Prediction, Reading } from '@/api/machine-detail-contract';
import { probability } from '@/lib/formats';

type Point = { time: number; [key: string]: number };
type Series = { key: string; label: string; colour: string; dashed?: boolean };

const primary = 'var(--color-primary)';
const referenceColour = '#9a3030';
const units = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 });
const time = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', minute: '2-digit' });
const timestamp = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'medium' });

const readingCharts = [
  { title: 'Air and process temperature', unit: '°C', series: [
    { key: 'process', label: 'Process', colour: primary },
    { key: 'air', label: 'Air', colour: '#805100', dashed: true },
  ] },
  { title: 'Spindle speed', unit: 'rpm', series: [{ key: 'speed', label: 'Spindle', colour: primary }] },
  { title: 'Torque', unit: 'Nm', series: [{ key: 'torque', label: 'Torque', colour: primary }] },
  { title: 'Tool wear', unit: 'min', series: [{ key: 'wear', label: 'Wear', colour: primary }] },
];

const riskSeries = [{ key: 'risk', label: 'Failure probability', colour: primary }];

function HistoryChart({ title, unit, points, series, threshold }: {
  title: string; unit: string; points: Point[]; series: Series[]; threshold?: number;
}) {
  return (
    <figure className="machine-chart">
      <figcaption>{title} <span>({unit})</span></figcaption>
      <ResponsiveContainer width="100%" height={165} minWidth={0}>
        <LineChart data={points} margin={{ top: 10, right: 24, bottom: 0, left: 3 }}>
          <XAxis dataKey="time" type="number" domain={['dataMin', 'dataMax']}
            tickFormatter={(value: number) => time.format(value)}
            tickCount={4} minTickGap={30} tick={{ fontSize: 12, fill: '#50636a' }} />
          <YAxis width={47} domain={unit === '%' ? [0, 100] : ['auto', 'auto']}
            tickCount={4} tick={{ fontSize: 12, fill: '#50636a' }} />
          <Tooltip labelFormatter={(value) => timestamp.format(Number(value))}
            formatter={(value) => `${units.format(Number(value))} ${unit}`} />
          {threshold !== undefined && <ReferenceLine y={threshold} stroke={referenceColour} strokeDasharray="5 4" />}
          {series.map((item) => (
            <Line key={item.key} dataKey={item.key} name={item.label} stroke={item.colour} strokeWidth={2}
              strokeDasharray={item.dashed ? '5 3' : undefined} dot={points.length === 1}
              isAnimationActive={false} />
          ))}
        </LineChart>
      </ResponsiveContainer>
      {threshold !== undefined && <p className="machine-chart-note">Dashed line: latest model threshold {units.format(threshold)}%</p>}
      {series.length > 1 && <p className="machine-chart-note">Solid: Process. Dashed: Air.</p>}
    </figure>
  );
}

function DataTables({ readings, predictions }: { readings: Point[]; predictions: Point[] }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <details className="machine-data" onToggle={(event) => setExpanded(event.currentTarget.open)}>
      <summary>View chart data as tables</summary>
      {expanded && readings.length > 0 && (
        <div className="machine-table-wrap" tabIndex={0} role="region" aria-label="Telemetry readings">
          <table>
            <caption>Telemetry readings</caption>
            <thead><tr>{['Time', 'Air (°C)', 'Process (°C)', 'Speed (rpm)', 'Torque (Nm)', 'Wear (min)'].map((col) =>
              <th key={col} scope="col">{col}</th>)}</tr></thead>
            <tbody>{readings.slice().reverse().map((row, i) => <tr key={`${row.time}-${i}`}>
              <th scope="row">{timestamp.format(row.time)}</th>
              {[row.air, row.process, row.speed, row.torque, row.wear].map((value, j) => <td key={j}>{units.format(value)}</td>)}
            </tr>)}</tbody>
          </table>
        </div>
      )}
      {expanded && predictions.length > 0 && (
        <div className="machine-table-wrap" tabIndex={0} role="region" aria-label="Prediction history">
          <table>
            <caption>Prediction history</caption>
            <thead><tr><th scope="col">Time</th><th scope="col">Probability</th><th scope="col">Threshold</th></tr></thead>
            <tbody>{predictions.slice().reverse().map((row, i) => <tr key={`${row.time}-${i}`}>
              <th scope="row">{timestamp.format(row.time)}</th>
              <td>{probability.format(row.risk / 100)}</td><td>{probability.format(row.threshold / 100)}</td>
            </tr>)}</tbody>
          </table>
        </div>
      )}
    </details>
  );
}

export function MachineTelemetry({ readings, predictions }: { readings: Reading[]; predictions: Prediction[] }) {
  const samples = readings.map((reading) => ({
    time: Date.parse(reading.ts), air: reading.air_temp_k - 273.15, process: reading.process_temp_k - 273.15,
    speed: reading.rotational_speed_rpm, torque: reading.torque_nm, wear: reading.tool_wear_min,
  }));
  const predicted = predictions.map((entry) => ({
    time: Date.parse(entry.ts), risk: entry.failure_probability * 100, threshold: entry.threshold * 100,
  }));
  const threshold = predicted.at(-1)?.threshold;

  return (
    <>
      {predicted.length > 0
        ? <HistoryChart title="Failure probability over time" unit="%" points={predicted} series={riskSeries} threshold={threshold} />
        : <p className="machine-panel">No prediction history is available.</p>}
      {samples.length > 0
        ? <div className="machine-charts">{readingCharts.map((chart) => <HistoryChart key={chart.title} {...chart} points={samples} />)}</div>
        : <p className="machine-panel">No sensor readings have arrived.</p>}
      {(samples.length > 0 || predicted.length > 0) && <DataTables readings={samples} predictions={predicted} />}
    </>
  );
}
