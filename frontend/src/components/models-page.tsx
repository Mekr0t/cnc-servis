import { useEffect } from 'react';
import { useDatasetAnalysis, useModelsReport, type ModelCandidate, type ModelsReport } from '@/api/models';
import { euros } from '@/lib/dispatch-format';
import { probability, wholeNumber as count } from '@/lib/formats';
import { FailureCounts, PrecisionRecall, SpeedTorque } from './models-charts';
import { Button } from './ui/button';

const names: Record<string, string> = {
  dummy: 'Dummy baseline', logreg: 'Logistic regression', random_forest: 'Random forest', xgboost: 'XGBoost',
};
const featureSets: Record<string, string> = { raw: 'Raw', raw_derived: 'Raw + derived' };
const score = new Intl.NumberFormat('en-GB', { minimumFractionDigits: 3, maximumFractionDigits: 3 });
const algorithmName = (algorithm: string) => names[algorithm] ?? algorithm.replaceAll('_', ' ');

function RetryReport({ description, busy, onRetry }: { description: string; busy: boolean; onRetry: () => void }) {
  return <div className="fleet-error">
    <p role="alert">{description}</p>
    <Button type="button" disabled={busy} onClick={onRetry}>{busy ? 'Retrying…' : 'Retry'}</Button>
  </div>;
}

function DatasetSection() {
  const query = useDatasetAnalysis();
  const analysis = query.data;
  return (
    <section className="machine-panel models-panel" aria-labelledby="dataset-title">
      <h2 id="dataset-title">Dataset analysis</h2>
      {query.isPending && <p className="empty" role="status">Loading dataset analysis…</p>}
      {query.isError && <RetryReport description="Could not load dataset analysis." busy={query.isFetching} onRetry={() => void query.refetch()} />}
      {analysis && (analysis.summary.rows === 0 ? <p className="empty">The dataset contains no readings.</p> : <>
        <dl className="models-summary">
          <div><dt>Readings</dt><dd>{count.format(analysis.summary.rows)}</dd></div>
          <div><dt>Failures</dt><dd>{count.format(analysis.summary.failure_count)}</dd></div>
          <div><dt>Failure prevalence</dt><dd>{probability.format(analysis.summary.failure_rate)}</dd></div>
          <div><dt>Always-healthy baseline</dt><dd>{probability.format(analysis.summary.dummy_accuracy)} accuracy</dd></div>
        </dl>
        <div className="models-charts"><FailureCounts analysis={analysis} /><SpeedTorque analysis={analysis} /></div>
      </>)}
    </section>
  );
}

function Comparison({ candidates, winner, rows }: { candidates: ModelCandidate[]; winner?: string; rows: number }) {
  const hasDummy = candidates.some((candidate) => candidate.algorithm === 'dummy');
  const thresholds = [...new Set(candidates.map((candidate) => candidate.test.threshold))];
  return <>
    <h3 id="comparison-title">Algorithm comparison</h3>
    <p className="machine-muted">Held-out test set of {count.format(rows)} readings.
      {thresholds.length === 1 ? ' Comparison threshold ' + probability.format(thresholds[0]) + '.' : ' Each row shows its evaluation threshold.'}</p>
    <div className="machine-table-wrap models-table" role="region" aria-labelledby="comparison-title" tabIndex={0}>
      <table>
        <thead><tr>{['Algorithm', 'Features', ...(thresholds.length > 1 ? ['Threshold'] : []),
          'F1', 'PR-AUC', 'Precision', 'Recall', ...(hasDummy ? ['Accuracy'] : []), 'Brier ↓'].map((column) =>
          <th scope="col" key={column}>{column}</th>)}</tr></thead>
        <tbody>{candidates.map((candidate) => {
          const test = candidate.test;
          return <tr key={candidate.name} data-selected={candidate.name === winner}>
            <th scope="row">{algorithmName(candidate.algorithm)}
              {candidate.name === winner && <span className="models-selected">Selected</span>}</th>
            <td>{featureSets[candidate.feature_set] ?? candidate.feature_set}</td>
            {thresholds.length > 1 && <td>{probability.format(test.threshold)}</td>}
            <td>{score.format(test.f1)}</td><td>{score.format(test.pr_auc)}</td>
            <td>{probability.format(test.precision)}</td><td>{probability.format(test.recall)}</td>
            {hasDummy && <td>{probability.format(test.accuracy)}</td>}<td>{score.format(test.brier)}</td>
          </tr>;
        })}</tbody>
      </table>
    </div>
    <p className="machine-muted">A model can score highly on accuracy by predicting healthy readings every time.
      F1 and PR-AUC show how well it finds rare failures. Lower Brier scores indicate more accurate probabilities.</p>
  </>;
}

function Confusion({ evaluation }: { evaluation: NonNullable<ModelsReport['threshold']> }) {
  const { tn, fp, fn, tp } = evaluation.test.confusion;
  return (
    <figure className="models-figure">
      <figcaption>Confusion matrix</figcaption>
      <p className="machine-muted">{probability.format(evaluation.value)} operating threshold on the held-out test set.</p>
      <div className="machine-table-wrap models-table" role="region" aria-label="Confusion matrix" tabIndex={0}>
        <table className="models-confusion">
          <thead><tr><th scope="col">Actual status</th><th scope="col">Predicted healthy</th><th scope="col">Predicted failure</th></tr></thead>
          <tbody>
            <tr><th scope="row">Healthy</th><td>{count.format(tn)}</td><td className="models-error-cell">{count.format(fp)}</td></tr>
            <tr><th scope="row">Failure</th><td className="models-error-cell">{count.format(fn)}</td><td>{count.format(tp)}</td></tr>
          </tbody>
        </table>
      </div>
      <p className="machine-muted">{count.format(fn)} missed failures and {count.format(fp)} false alarms.</p>
    </figure>
  );
}

function ModelSection() {
  const query = useModelsReport();
  const report = query.data;
  const winner = report?.candidates.find((candidate) => candidate.name === report.winner?.name);
  const evaluation = report?.threshold;
  const confusion = evaluation?.test.confusion;
  const modeTest = report?.modes?.test;
  const modeRows = Object.entries(modeTest?.per_mode ?? {});
  const selectedCurve = evaluation?.pr_curve;
  const calibratedCurveAvailable = selectedCurve !== undefined && selectedCurve.recall.length > 1;
  const curve = calibratedCurveAvailable ? selectedCurve : winner?.pr_curve;
  const operating = calibratedCurveAvailable ? evaluation?.test : winner?.test;
  const total = confusion ? confusion.tp + confusion.fn + confusion.tn + confusion.fp : 0;
  const noSkill = confusion && total > 0 ? (confusion.tp + confusion.fn) / total : undefined;

  return (
    <section className="machine-panel models-panel" aria-labelledby="performance-title">
      <h2 id="performance-title">Model performance</h2>
      {query.isPending && <p className="empty" role="status">Loading model report…</p>}
      {query.isError && <RetryReport description="Could not load the model report." busy={query.isFetching} onRetry={() => void query.refetch()} />}
      {report && <>
        <dl className="models-summary">
          {report.active_model && <>
            <div><dt>Active model</dt><dd>{algorithmName(report.active_model.algorithm)}<span>{report.active_model.version}</span></dd></div>
            <div><dt>Active threshold</dt><dd>{probability.format(report.active_model.threshold)}</dd></div>
          </>}
          {winner && <div><dt>Selected in this report</dt><dd>{algorithmName(winner.algorithm)}
            <span>{featureSets[winner.feature_set] ?? winner.feature_set} features</span></dd></div>}
          {evaluation && <div><dt>Cost-based threshold in this report</dt><dd>{probability.format(evaluation.value)}
            <span>Calibration: {evaluation.calibration}</span></dd></div>}
        </dl>
        {!report.active_model && !__MOCK_API__ && <p className="machine-muted">No active model was reported.</p>}
        {evaluation && <p className="machine-muted models-threshold-note">
          The operating threshold minimises estimated cost on training predictions evaluated out of fold.
          Each missed failure costs {euros.format(evaluation.c_fn_eur)} and each false alarm costs {euros.format(evaluation.c_fp_eur)}.
        </p>}
        {report.candidates.length > 0 ? <Comparison candidates={report.candidates} winner={winner?.name} rows={report.dataset.test_rows} />
          : <p className="empty">No algorithm comparison is available yet.</p>}
        {(evaluation || (curve && operating)) && <div className="models-charts models-evaluation">
          {evaluation && <Confusion evaluation={evaluation} />}
          {curve && operating && <PrecisionRecall curve={curve} operating={operating} baseline={noSkill}
            evaluation={calibratedCurveAvailable ? 'Selected model at the cost-based operating point.'
              : 'Selected candidate before deployment calibration, as evaluated in the algorithm comparison.'} />}
        </div>}
        {modeTest && modeRows.length > 0 && <>
          <h3 id="mode-recall-title">Per-mode recall</h3>
          <p className="machine-muted">Mode classifier on the held-out test set at a {probability.format(modeTest.threshold)} threshold.</p>
          <div className="machine-table-wrap models-table" role="region" aria-labelledby="mode-recall-title" tabIndex={0}>
            <table>
              <thead><tr><th scope="col">Mode</th><th scope="col">Recall</th><th scope="col">Test failures with this mode</th></tr></thead>
              <tbody>{modeRows.map(([mode, entry]) => <tr key={mode}>
                <th scope="row">{mode}</th><td>{probability.format(entry.recall)}</td><td>{count.format(entry.support)}</td>
              </tr>)}</tbody>
            </table>
          </div>
        </>}
      </>}
    </section>
  );
}

export function ModelsPage() {
  useEffect(() => { document.title = 'Models & data | CNC Servis'; }, []);
  return <>
    <header className="screen-title models-heading">
      <h1>Models &amp; data</h1>
      <p className="machine-muted">Review failure patterns, model performance and the threshold used for maintenance decisions.</p>
      {__MOCK_API__ && <p className="fleet-source">Sample reports</p>}
    </header>
    <DatasetSection />
    <ModelSection />
  </>;
}
