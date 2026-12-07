import { useEffect, useMemo, useState } from 'react';
import { ApiError } from '@/api/client';
import { useMachine } from '@/api/machine-detail';
import { useModelsReport, type ModelsReport } from '@/api/models';
import { useWhatIfMachines, useWhatIfPrediction, type WhatIfInput, type WhatIfPrediction } from '@/api/what-if';
import { decimal, displayDate, euros, probability, signedContribution } from '@/lib/formats';
import { HDF_DELTA_T_K, HDF_SPINDLE_SPEED_RPM } from '@/lib/telemetry-limits';
import { POWER_MAX_W, POWER_MIN_W, STRAIN_LIMITS, TOOL_LIFE_MIN } from '@/lib/what-if-limits';
import { DigitalTwin } from '@/twin/digital-twin';
import { highestPriority } from '@/twin/twin-state';
import { LoadError } from './load-error';
import { Priority, RecommendationRole, StatusBadge } from './status-badge';

const debounceMs = 300;
const celsiusOffset = 273.15;

const initialInput: WhatIfInput = {
  quality_variant: 'M', air_temp_k: 302.15, process_temp_k: 310.45,
  rotational_speed_rpm: 1310, torque_nm: 52.3, tool_wear_min: 140,
};

type ReadingKey = 'air_temp_k' | 'process_temp_k' | 'rotational_speed_rpm' | 'torque_nm' | 'tool_wear_min';
type RangeSpec = { key: ReadingKey; label: string; unit: string; min: number; max: number; step: number; hint?: string };

// Observed AI4I input ranges, converted from K for the temperature controls.
const fallbackRanges: RangeSpec[] = [
  { key: 'air_temp_k', label: 'Air temperature', unit: '°C', min: 22.15, max: 31.35, step: 0.05 },
  { key: 'process_temp_k', label: 'Process temperature', unit: '°C', min: 32.55, max: 40.65, step: 0.05 },
  { key: 'rotational_speed_rpm', label: 'Spindle speed', unit: 'rpm', min: 1168, max: 2886, step: 1,
    hint: 'HDF reference ' + decimal.format(HDF_SPINDLE_SPEED_RPM) + ' rpm' },
  { key: 'torque_nm', label: 'Torque', unit: 'Nm', min: 3.8, max: 76.6, step: 0.1 },
  { key: 'tool_wear_min', label: 'Tool wear', unit: 'min', min: 0, max: 253, step: 1,
    hint: 'Service interval ' + TOOL_LIFE_MIN + ' min' },
];

function sliderRanges(columns: ModelsReport['input_ranges']['columns'] | undefined): RangeSpec[] {
  return fallbackRanges.map((range) => {
    const bounds = columns?.[range.key];
    if (!bounds || !Number.isFinite(bounds.min) || !Number.isFinite(bounds.max) || bounds.min >= bounds.max
      || (range.step === 1 && (!Number.isInteger(bounds.min) || !Number.isInteger(bounds.max)))) return range;
    if (range.unit !== '°C') return { ...range, min: bounds.min, max: bounds.max };
    return {
      ...range,
      min: Number((bounds.min - celsiusOffset).toFixed(2)),
      max: Number((bounds.max - celsiusOffset).toFixed(2)),
    };
  });
}

function clampInputs(input: WhatIfInput, ranges: RangeSpec[]): WhatIfInput {
  const bounded = { ...input };
  for (const { key, unit, min, max } of ranges) {
    const offset = unit === '°C' ? celsiusOffset : 0;
    const lower = offset ? Number((min + offset).toFixed(2)) : min;
    const upper = offset ? Number((max + offset).toFixed(2)) : max;
    bounded[key] = Math.min(upper, Math.max(lower, input[key]));
  }
  return bounded;
}

const modeLabels: Record<string, string> = {
  HDF: 'Heat dissipation (HDF)', PWF: 'Power (PWF)', OSF: 'Overstrain (OSF)', TWF: 'Tool wear (TWF)',
};

const factorLabels: Record<string, string> = {
  delta_t_k: 'Temperature difference', rotational_speed_rpm: 'Spindle speed', torque_nm: 'Torque',
  tool_wear_min: 'Tool wear', power_w: 'Power', strain_min_nm: 'Tool strain',
  air_temp_k: 'Air temperature', process_temp_k: 'Process temperature', variant_code: 'Quality variant',
  tool_life_remaining_min: 'Remaining tool life',
};

function TelemetrySlider({ spec, value, onChange }: { spec: RangeSpec; value: number; onChange: (value: number) => void }) {
  const { key, label, unit, min, max, step, hint } = spec;
  const id = 'what-if-' + key;
  const display = unit === '°C' ? Number((value - celsiusOffset).toFixed(2)) : value;
  const valueText = decimal.format(display) + ' ' + unit;
  return (
    <div className="what-if-range">
      <div className="what-if-range-line">
        <label htmlFor={id}>{label}</label>
        <span className="what-if-number" aria-hidden="true">{valueText}</span>
      </div>
      <input id={id} type="range" min={min} max={max} step={step} value={display}
        aria-valuetext={valueText} aria-describedby={id + '-limits'} onChange={(event) => {
          const next = event.currentTarget.valueAsNumber;
          onChange(unit === '°C' ? Number((next + celsiusOffset).toFixed(2)) : next);
        }} />
      <p className="machine-muted" id={id + '-limits'}>
        {decimal.format(min)}–{decimal.format(max)} {unit}{hint && ' · ' + hint}
      </p>
    </div>
  );
}

function DerivedValues({ values, input }: { values: WhatIfPrediction['derived']; input: WhatIfInput }) {
  const { delta_t_k, power_w, strain_min_nm, tool_life_remaining_min } = values;
  const strainLimit = STRAIN_LIMITS[input.quality_variant];
  const lowSpeed = input.rotational_speed_rpm < HDF_SPINDLE_SPEED_RPM;
  const metrics = [
    { label: 'Temperature difference (ΔT)', value: decimal.format(delta_t_k) + ' K',
      reference: 'HDF reference ' + HDF_DELTA_T_K + ' K',
      warning: delta_t_k < HDF_DELTA_T_K ? 'Below reference' : '' },
    { label: 'Spindle speed', value: decimal.format(input.rotational_speed_rpm) + ' rpm',
      reference: 'HDF reference ' + decimal.format(HDF_SPINDLE_SPEED_RPM) + ' rpm',
      warning: lowSpeed ? 'Below reference' : '' },
    { label: 'Power', value: decimal.format(power_w) + ' W',
      reference: decimal.format(POWER_MIN_W) + '–' + decimal.format(POWER_MAX_W) + ' W',
      warning: power_w > POWER_MAX_W ? 'Above upper limit' : power_w < POWER_MIN_W ? 'Below lower limit' : '' },
    { label: 'Tool strain', value: decimal.format(strain_min_nm) + ' min·Nm',
      reference: 'Limit ' + decimal.format(strainLimit) + ' min·Nm (' + input.quality_variant + ')',
      warning: strain_min_nm > strainLimit ? 'Above limit' : '' },
    { label: 'Remaining tool life', value: decimal.format(tool_life_remaining_min) + ' min',
      reference: 'Service interval ' + TOOL_LIFE_MIN + ' min', warning: tool_life_remaining_min <= 0 ? 'Service due' : '' },
  ];
  return (
    <>
      <h3>Derived values and limits</h3>
      <dl className="what-if-metrics">{metrics.map((metric) => (
        <div key={metric.label} data-warning={Boolean(metric.warning)}>
          <dt>{metric.label}<span className="machine-muted">{metric.reference}</span></dt>
          <dd className="what-if-number">{metric.value}{metric.warning && <span>{metric.warning}</span>}</dd>
        </div>
      ))}</dl>
    </>
  );
}

function PredictionResult({ result, input }: { result: WhatIfPrediction; input: WhatIfInput }) {
  const modes = Object.entries(result.mode_probabilities).sort((a, b) => b[1] - a[1]);
  const actions = result.recommendations.slice().sort((a, b) => Number(b.is_primary) - Number(a.is_primary));
  return (
    <>
      <div className="what-if-gauge" data-alert={result.is_failure_predicted}>
        <p><strong className="what-if-probability">{probability.format(result.failure_probability)}</strong> failure probability</p>
        <div className="what-if-track" aria-hidden="true">
          <span style={{ width: result.failure_probability * 100 + '%' }} />
          <span className="what-if-marker" style={{ left: result.threshold * 100 + '%' }} />
        </div>
        <p><StatusBadge tone={result.is_failure_predicted ? 'danger' : 'success'}>
          {result.is_failure_predicted ? 'Failure predicted' : 'Below threshold'}
        </StatusBadge>
          <span className="machine-muted">{probability.format(result.threshold)} model threshold</span></p>
      </div>
      <DerivedValues values={result.derived} input={input} />
      <h3>Failure modes</h3>
      {modes.length ? <dl className="machine-pairs">{modes.map(([mode, value]) => (
        <div key={mode}><dt>{modeLabels[mode] ?? mode}</dt><dd>{probability.format(value)}</dd></div>
      ))}</dl> : <p className="machine-muted">No mode probabilities were returned.</p>}
      {result.is_failure_predicted && Boolean(result.top_factors?.length) && <>
        <h3>Top factors</h3>
        <dl className="machine-pairs">{result.top_factors?.slice(0, 3).map((factor) => (
          <div key={factor.feature}>
            <dt>{factorLabels[factor.feature] ?? factor.feature.replaceAll('_', ' ')}</dt>
            <dd>{signedContribution.format(factor.contribution)}</dd>
          </div>
        ))}</dl>
        <p className="machine-muted">Signed SHAP contributions for this prediction.</p>
      </>}
      <h3>Recommendations</h3>
      {actions.length ? <ul className="what-if-actions">{actions.map((action) => (
        <li key={action.action_code}>
          <div className="what-if-action-title">
            <h4>{action.action_name}</h4>
            <p className="record-meta"><RecommendationRole isPrimary={action.is_primary} /> <Priority value={action.priority} /></p>
          </div>
          <p>{action.rationale}</p>
          <dl className="what-if-costs">
            <div><dt>Expected loss</dt><dd>{euros.format(action.risk_eur)}</dd></div>
            <div><dt>Action cost</dt><dd>{euros.format(action.action_cost_eur)}</dd></div>
            <div><dt>Net benefit</dt><dd>{euros.format(action.net_benefit_eur)}</dd></div>
            {action.deadline_at && <div><dt>Deadline</dt><dd>{displayDate(action.deadline_at)}</dd></div>}
          </dl>
        </li>
      ))}</ul> : <p className="machine-muted">No action is recommended for these inputs.</p>}
    </>
  );
}

export function WhatIfPage() {
  const [draft, setInput] = useState(initialInput);
  const [debounced, setDebounced] = useState<WhatIfInput>();
  const models = useModelsReport();
  const columns = models.data?.input_ranges?.columns;
  const ranges = useMemo(() => sliderRanges(columns), [columns]);
  const input = useMemo(() => clampInputs(draft, ranges), [draft, ranges]);
  const current = !models.isPending && input === debounced ? debounced : undefined;
  const machines = useWhatIfMachines();
  const selectedMachine = useMachine(input.machine_id ?? null, { poll: false });
  const prediction = useWhatIfPrediction(current);
  const result = current ? prediction.data : undefined;
  const priority = result && (result.priority ?? highestPriority(result.recommendations));

  useEffect(() => { document.title = 'What-if simulator | CNC Servis'; }, []);
  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(input), debounceMs);
    return () => window.clearTimeout(timer);
  }, [input]);

  return (
    <>
      <header className="screen-title what-if-heading">
        <h1>What-if simulator</h1>
        <p className="machine-muted">Preview how telemetry changes failure probability and maintenance recommendations.</p>
        {__MOCK_API__ && <p className="fleet-source">Sample data</p>}
      </header>
      <div className="what-if-layout">
        <section className="machine-panel what-if-inputs" aria-labelledby="what-if-inputs">
          <h2 id="what-if-inputs">Simulation inputs</h2>
          <div className="what-if-context">
            <div className="machine-scenario">
              <label htmlFor="what-if-machine">Machine context</label>
              <select id="what-if-machine" value={input.machine_id ?? ''} onChange={(event) => {
                const value = event.currentTarget.value;
                setInput((previous) => ({ ...previous, machine_id: value ? Number(value) : undefined }));
              }}>
                <option value="">Default context</option>
                {machines.data?.map((machine) => <option key={machine.id} value={machine.id}>{machine.code}</option>)}
              </select>
            </div>
            <div className="machine-scenario">
              <label htmlFor="what-if-variant">Quality variant</label>
              <select id="what-if-variant" value={input.quality_variant} onChange={(event) => {
                const variant = event.currentTarget.value;
                if (variant === 'L' || variant === 'M' || variant === 'H') {
                  setInput((previous) => ({ ...previous, quality_variant: variant }));
                }
              }}>
                <option value="L">L</option><option value="M">M</option><option value="H">H</option>
              </select>
            </div>
          </div>
          {machines.isPending && <p className="machine-muted" role="status">Loading machine options…</p>}
          {machines.isError && <LoadError message="Could not load machine options. You can use the default context."
            busy={machines.isFetching} onRetry={() => void machines.refetch()} />}
          {machines.data?.length === 0 && !machines.isError &&
            <p className="machine-muted">No machines are available. You can use the default context.</p>}
          {ranges.map((range) => <TelemetrySlider key={range.key} spec={range} value={input[range.key]}
            onChange={(value) => setInput((previous) => ({ ...previous, [range.key]: value }))} />)}
          <button type="button" className="what-if-reset" onClick={() => setInput(initialInput)}>Reset inputs</button>
          <p className="machine-muted what-if-note">Simulation results are never saved to the fleet.</p>
        </section>

        <section className="machine-panel what-if-result" aria-labelledby="what-if-result">
          <h2 id="what-if-result">Prediction preview</h2>
          {prediction.isError ? <LoadError busy={prediction.isFetching} onRetry={() => void prediction.refetch()}
            message={prediction.error instanceof ApiError && prediction.error.status === 503
              ? 'The prediction model is unavailable. Try again shortly.' : 'Could not calculate the prediction. Try again.'} /> : <p className={prediction.data ? 'sr-only' : 'empty'} role="status">
            {prediction.data ? 'Prediction updated. ' + probability.format(prediction.data.failure_probability) + ' failure probability.'
              : 'Calculating prediction…'}
          </p>}
          {current && result && <PredictionResult result={result} input={current} />}
        </section>
      </div>
      <DigitalTwin title="Digital twin preview" machineModel={selectedMachine.data?.model}
        reading={input} priority={priority} />
    </>
  );
}
