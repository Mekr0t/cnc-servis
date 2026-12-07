import { HDF_DELTA_T_K, HDF_SPINDLE_SPEED_RPM } from '@/lib/telemetry-limits';
import { POWER_MAX_W, POWER_MIN_W, STRAIN_LIMITS, TOOL_LIFE_MIN } from '@/lib/what-if-limits';
import { SAMPLE_THRESHOLD } from './sample-machine-fields';
import { samplePreview } from './sample-recommendation';
import type { WhatIfInput, WhatIfPrediction } from './what-if';

// Interactive sample data used only in development. Live features and predictions come from /predict.
const samples = {
  PWF: { action: 'DRIVE_INSPECTION', name: 'Inspect the spindle drive', failureMode: 'PWF', downtime: 1, probability: 0.88, mode: 0.84, priority: 'P1',
    loss: 2_268, cost: 540, benefit: 1_388, rationale: 'Power is outside the working range. Inspect the spindle drive and wiring.' },
  OSF: { action: 'LOAD_REDUCE', name: 'Reduce cutting load', failureMode: 'OSF', downtime: 0, probability: 0.82, mode: 0.76, priority: 'P2',
    loss: 1_026, cost: 79.5, benefit: 639, rationale: 'Tool strain exceeds the limit for this quality variant. Reduce the cutting load.' },
  HDF: { action: 'SPEED_ADJUST', name: 'Adjust spindle speed', failureMode: 'HDF', downtime: 0, probability: 0.72, mode: 0.68, priority: 'P2',
    loss: 972.5, cost: 34.5, benefit: 495.6, rationale: 'Temperature difference and spindle speed are low. Adjust the spindle speed.' },
  wear: { action: 'TOOL_REPLACE', name: 'Replace the tool', failureMode: 'TWF', downtime: 0.5, probability: 0.28, mode: 0, priority: 'P2',
    loss: 560, cost: 217.5, benefit: 314.5, rationale: 'The tool has reached its service interval. Replace it before the next run.' },
} as const;

export function getSampleWhatIf(input: WhatIfInput): WhatIfPrediction {
  const { process_temp_k, air_temp_k, rotational_speed_rpm, torque_nm, tool_wear_min, quality_variant } = input;
  const delta_t_k = Math.round((process_temp_k - air_temp_k) * 100) / 100;
  const power_w = torque_nm * rotational_speed_rpm * 2 * Math.PI / 60;
  const strain_min_nm = torque_nm * tool_wear_min;
  const tool_life_remaining_min = Math.max(0, TOOL_LIFE_MIN - tool_wear_min);
  const powerFault = power_w < POWER_MIN_W || power_w > POWER_MAX_W;
  const strainFault = strain_min_nm > STRAIN_LIMITS[quality_variant];
  const coolingFault = delta_t_k < HDF_DELTA_T_K && rotational_speed_rpm < HDF_SPINDLE_SPEED_RPM;
  const sample = powerFault ? samples.PWF : strainFault ? samples.OSF : coolingFault ? samples.HDF
    : tool_life_remaining_min === 0 ? samples.wear : undefined;
  const failure_probability = sample?.probability ?? 0.12;
  const threshold = SAMPLE_THRESHOLD;
  const criticality = input.machine_id === 5 ? 'A' : 'B';
  return {
    model_version: 'sample-what-if',
    failure_probability, threshold, is_failure_predicted: failure_probability >= threshold,
    top_factors: null,
    mode_probabilities: { TWF: 0.02, PWF: powerFault ? samples.PWF.mode : 0.03, OSF: strainFault ? samples.OSF.mode : 0.05,
      HDF: coolingFault ? samples.HDF.mode : 0.03 },
    derived: { delta_t_k, power_w, strain_min_nm, tool_life_remaining_min },
    priority: sample?.priority ?? null,
    recommendations: sample ? [samplePreview(
      { action_code: sample.action, action_name: sample.name, priority: sample.priority, rationale: sample.rationale },
      { risk_eur: sample.loss, action_cost_eur: sample.cost, net_benefit_eur: sample.benefit },
      { p_failure: failure_probability, most_likely_mode: sample.failureMode, criticality,
        downtime_hours: sample.downtime, hourly_downtime_cost_eur: criticality === 'A' ? 250 : 150,
        deadline_hours: sample.priority === 'P1' ? 1 : 8 },
    )] : [],
  };
}
