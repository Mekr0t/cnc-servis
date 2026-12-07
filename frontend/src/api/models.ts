import { useQuery } from '@tanstack/react-query';
import { getJson } from './client';
import type { components } from './schema';

export type DatasetAnalysis = components['schemas']['DatasetAnalysis'];
export type ModelsReport = components['schemas']['ModelsReport'];
export type ModelCandidate = components['schemas']['ModelCandidate'];
export type PrecisionRecallCurve = components['schemas']['PrecisionRecallCurve'];

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function natural(value: unknown): value is number {
  return finite(value) && Number.isSafeInteger(value) && value >= 0;
}

function fraction(value: unknown): boolean {
  return finite(value) && value >= 0 && value <= 1;
}

function items(value: unknown, check: (item: unknown) => boolean): value is unknown[] {
  return Array.isArray(value) && value.every(check);
}

function coordinates(value: unknown): boolean {
  return record(value) && finite(value.rpm) && finite(value.torque);
}

function isDataset(value: unknown): value is DatasetAnalysis {
  if (!record(value)) return false;
  const { summary, class_distribution: counts, speed_torque: plot, mode_colors: colors } = value;
  return record(summary) && natural(summary.rows) && natural(summary.failure_count) && summary.failure_count <= summary.rows
    && fraction(summary.failure_rate) && fraction(summary.dummy_accuracy)
    && record(counts) && items(counts.classes, (row) => record(row) && natural(row.count) && typeof row.label === 'string'
      && (row.failure === 0 || row.failure === 1) && finite(row.percent))
    && items(counts.modes, (row) => record(row) && natural(row.count) && typeof row.label === 'string' && typeof row.mode === 'string')
    && record(colors) && Object.values(colors).every((color) => typeof color === 'string' && /^#[0-9a-f]{6}$/i.test(color))
    && record(plot) && items(plot.points, (point) => record(point) && coordinates(point)
      && typeof point.mode === 'string' && (point.failure === 0 || point.failure === 1))
    && items(plot.isolines, (line) => record(line) && finite(line.power_w) && items(line.points, coordinates));
}

function isCurve(value: unknown): boolean {
  return record(value) && items(value.precision, fraction) && items(value.recall, fraction)
    && value.precision.length === value.recall.length;
}

function isScores(value: unknown): value is Record<string, unknown> {
  return record(value) && ['accuracy', 'brier', 'f1', 'pr_auc', 'precision', 'recall', 'threshold']
    .every((key) => fraction(value[key]));
}

function isConfusion(value: unknown): boolean {
  return record(value) && ['tn', 'fp', 'fn', 'tp'].every((key) => natural(value[key]));
}

function isModels(value: unknown): value is ModelsReport {
  if (!record(value)) return false;
  const { dataset, candidates, winner, threshold, active_model, modes } = value;
  if (!record(dataset) || !natural(dataset.test_rows) || !items(candidates, (candidate) =>
    record(candidate) && typeof candidate.name === 'string' && typeof candidate.algorithm === 'string'
    && typeof candidate.feature_set === 'string' && isScores(candidate.test) && isCurve(candidate.pr_curve))) return false;
  if (winner !== null && !(record(winner) && candidates.some((candidate) =>
    record(candidate) && candidate.name === winner.name))) return false;
  if (threshold !== null && !(record(threshold) && fraction(threshold.value) && typeof threshold.calibration === 'string'
    && finite(threshold.c_fn_eur) && finite(threshold.c_fp_eur) && isScores(threshold.test)
    && threshold.test.threshold === threshold.value && isConfusion(threshold.test.confusion)
    && (threshold.pr_curve === undefined || isCurve(threshold.pr_curve)))) return false;
  if (active_model != null && !(record(active_model) && typeof active_model.version === 'string'
    && typeof active_model.algorithm === 'string' && fraction(active_model.threshold))) return false;
  return modes == null || (record(modes) && record(modes.test) && fraction(modes.test.threshold)
    && record(modes.test.per_mode) && Object.values(modes.test.per_mode).every((row) =>
      record(row) && fraction(row.recall) && natural(row.support)));
}

export function useDatasetAnalysis() {
  return useQuery({
    queryKey: ['dataset-analysis'],
    queryFn: async ({ signal }) => {
      const payload: unknown = __MOCK_API__ ? (await import('../../mocks/dataset-analysis.json')).default
        : await getJson('/analytics/dataset', signal);
      if (!isDataset(payload)) throw new Error('The API returned an invalid dataset analysis.');
      return payload;
    },
    staleTime: 300_000,
    retry: false,
  });
}

export function useModelsReport() {
  return useQuery({
    queryKey: ['models-report'],
    queryFn: async ({ signal }) => {
      const payload: unknown = __MOCK_API__ ? (await import('../../mocks/models-report.json')).default
        : await getJson('/models', signal);
      if (!isModels(payload)) throw new Error('The API returned an invalid model report.');
      return payload;
    },
    staleTime: 60_000,
    retry: false,
  });
}
