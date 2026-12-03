import { HDF_DELTA_T_K, HDF_SPINDLE_SPEED_RPM } from '@/lib/telemetry-limits';
import { POWER_MAX_W, POWER_MIN_W, STRAIN_LIMITS, TOOL_LIFE_MIN } from '@/lib/what-if-limits';
import type { WhatIfInput, WhatIfPrediction } from './what-if';

// Interactive sample data used only in development. Live features and predictions come from /predict.
const samples = {
  PWF: { action: 'DRIVE_INSPECTION', probability: 0.88, mode: 0.84, priority: 'P1',
    loss: 2_268, cost: 540, benefit: 1_388, rationale: 'Power is outside the working range. Inspect the spindle drive and wiring.' },
  OSF: { action: 'LOAD_REDUCE', probability: 0.82, mode: 0.76, priority: 'P2',
    loss: 1_026, cost: 79.5, benefit: 639, rationale: 'Tool strain exceeds the limit for this quality variant. Reduce the cutting load.' },
  HDF: { action: 'SPEED_ADJUST', probability: 0.72, mode: 0.68, priority: 'P2',
    loss: 972.5, cost: 34.5, benefit: 495.6, rationale: 'Temperature difference and spindle speed are low. Adjust the spindle speed.' },
  wear: { action: 'TOOL_REPLACE', probability: 0.28, mode: 0, priority: 'P2',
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
  const threshold = 0.30;
  return {
    model_version: 'sample-what-if',
    failure_probability, threshold, is_failure_predicted: failure_probability >= threshold,
    mode_probabilities: { PWF: powerFault ? samples.PWF.mode : 0.03, OSF: strainFault ? samples.OSF.mode : 0.05,
      HDF: coolingFault ? samples.HDF.mode : 0.03 },
    derived: { delta_t_k, power_w, strain_min_nm, tool_life_remaining_min },
    priority: sample?.priority ?? null,
    recommendations: sample ? [{
      action_code: sample.action, is_primary: true, priority: sample.priority, risk_eur: sample.loss,
      action_cost_eur: sample.cost, net_benefit_eur: sample.benefit, deadline_at: null, rationale: sample.rationale,
    }] : [],
  };
}
