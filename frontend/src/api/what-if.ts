import { useQuery } from '@tanstack/react-query';
import { getJson, postJson } from './client';
import { getMockFleet } from './fleet-mock';
import { getSampleWhatIf } from './what-if-mock';
import type { components } from './schema';

export type WhatIfInput = components['schemas']['WhatIfInput'];
export type WhatIfPrediction = components['schemas']['WhatIfPrediction'];
type MachineOption = { id: number; code: string };

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function finite(value: unknown): value is number {
  return typeof value === 'number' && Number.isFinite(value);
}

function fraction(value: unknown): boolean {
  return finite(value) && value >= 0 && value <= 1;
}

function isMachineOption(value: unknown): value is MachineOption {
  return record(value) && finite(value.id) && Number.isSafeInteger(value.id)
    && value.id > 0 && typeof value.code === 'string';
}

function isRecommendation(value: unknown): boolean {
  if (!record(value)) return false;
  const { action_code, action_name, is_primary, priority, risk_eur, action_cost_eur, net_benefit_eur, deadline_at, rationale } = value;
  return typeof action_code === 'string' && typeof action_name === 'string' && typeof is_primary === 'boolean'
    && typeof priority === 'string' && ['P1', 'P2', 'P3', 'P4'].includes(priority)
    && finite(risk_eur) && finite(action_cost_eur) && finite(net_benefit_eur) && typeof rationale === 'string'
    && typeof deadline_at === 'string' && Number.isFinite(Date.parse(deadline_at));
}

function isPrediction(value: unknown): value is WhatIfPrediction {
  if (!record(value)) return false;
  const { model_version, failure_probability, threshold, is_failure_predicted, mode_probabilities, derived,
    top_factors, priority, recommendations } = value;
  return typeof model_version === 'string' && fraction(failure_probability) && fraction(threshold)
    && typeof is_failure_predicted === 'boolean' && record(mode_probabilities)
    && Object.values(mode_probabilities).every(fraction) && record(derived)
    && [derived.delta_t_k, derived.power_w, derived.strain_min_nm, derived.tool_life_remaining_min].every(finite)
    && (top_factors == null || (Array.isArray(top_factors) && top_factors.every((factor: unknown) =>
      record(factor) && typeof factor.feature === 'string' && finite(factor.value) && finite(factor.contribution))))
    && (priority == null || (typeof priority === 'string' && ['P1', 'P2', 'P3', 'P4'].includes(priority)))
    && Array.isArray(recommendations) && recommendations.every(isRecommendation);
}

export function useWhatIfMachines() {
  return useQuery({
    queryKey: ['what-if', 'machines'],
    queryFn: async ({ signal }) => {
      if (__MOCK_API__) return getMockFleet().machines;
      const response = await getJson('/machines', signal);
      if (!Array.isArray(response) || !response.every(isMachineOption)) {
        throw new Error('The API returned an invalid machine list.');
      }
      return response;
    },
    staleTime: 60_000,
  });
}

export function useWhatIfPrediction(input: WhatIfInput | undefined) {
  return useQuery({
    queryKey: ['what-if', 'prediction', input],
    enabled: input !== undefined,
    queryFn: async ({ signal }) => {
      if (input === undefined) throw new Error('Prediction input is missing.');
      if (__MOCK_API__) return getSampleWhatIf(input);
      const response = await postJson('/predict', input, signal);
      if (!isPrediction(response)) throw new Error('The API returned an invalid prediction.');
      return response;
    },
    retry: false,
    staleTime: Infinity,
    gcTime: 0,
  });
}
