import { ApiError } from './client';
import { sampleCompletionTime, sampleDispatchMachine, sampleOrders, sampleRecommendations, sampleToolChanges } from './dispatch-mock';
import type { MachineDetail, Prediction, Reading, Recommendation, Scenario, WorkOrder } from './machine-detail-contract';

const interval = 5_000;
const warmup = 55_000;
const modelThreshold = 0.30;
const startupTime = Date.now();
const changes = new Map<number, Array<{ scenario: Scenario; at: number }>>();

const profiles = {
  normal: { air: 300, process: 310.5, speed: 1510, torque: 42, wear: 85, probability: 0.12 },
  overheat: { air: 302.1, process: 310.4, speed: 1310, torque: 52.3, wear: 140, probability: 0.72 },
  overload: { air: 302, process: 312, speed: 1390, torque: 68, wear: 175, probability: 0.90 },
  power: { air: 300, process: 311, speed: 1510, torque: 15, wear: 30, probability: 0.85 },
  wear: { air: 300, process: 310.5, speed: 1510, torque: 44, wear: 185, probability: 0.42 },
} satisfies Record<Scenario, Record<string, number>>;

function history(id: number) {
  if (id < 1 || id > 6) throw new ApiError(404);
  const existing = changes.get(id);
  if (existing) {
    const completedAt = sampleCompletionTime(id);
    if (completedAt !== undefined && completedAt > existing[existing.length - 1].at) {
      existing.push({ scenario: 'normal', at: completedAt });
    }
    return existing;
  }
  const initial: Array<{ scenario: Scenario; at: number }> = [{ scenario: 'normal', at: startupTime }];
  changes.set(id, initial);
  return initial;
}

function sample(id: number, at: number) {
  const events = history(id);
  let index = events.length - 1;
  while (index >= 0 && events[index].at > at) index -= 1;
  const change = events[index];
  const scenario = change?.scenario ?? 'normal';
  const base = profiles.normal;
  const target = profiles[scenario];
  const progress = change ? Math.max(0, Math.min(1, (at - change.at) / warmup)) : 0;
  const blend = (name: keyof typeof base) => base[name] + progress * (target[name] - base[name]);
  const wobble = Math.sin(at / 19_000 + id);
  const ts = new Date(at).toISOString();
  const replacedAt = sampleToolChanges(id).filter((time) => time <= at).at(-1);
  const toolWear = replacedAt === undefined ? Math.round(blend('wear')) : Math.floor((at - replacedAt) / 60_000);
  const reading: Reading = {
    ts, air_temp_k: blend('air') + wobble * 0.2, process_temp_k: blend('process') + wobble * 0.2,
    rotational_speed_rpm: Math.round(blend('speed') + wobble * 15),
    torque_nm: blend('torque') + wobble * 0.8, tool_wear_min: toolWear,
  };
  const probability = blend('probability');
  const prediction: Prediction = {
    ts, failure_probability: probability, threshold: modelThreshold,
    is_failure_predicted: probability >= modelThreshold,
    mode_probabilities: {
      HDF: scenario === 'overheat' ? probability * 0.94 : 0.03,
      PWF: scenario === 'power' ? probability * 0.97 : 0.03,
      OSF: scenario === 'overload' ? probability * 0.97 : 0.05,
      TWF: scenario === 'wear' ? probability * 0.40 : 0.02,
    },
    top_factors: scenario === 'overheat' && probability >= modelThreshold ? [
      { feature: 'delta_t_k', value: reading.process_temp_k - reading.air_temp_k, contribution: 0.31 },
      { feature: 'rotational_speed_rpm', value: reading.rotational_speed_rpm, contribution: 0.22 },
    ] : null,
  };
  return { reading, prediction };
}

export function getSampleMachine(id: number): MachineDetail {
  const timeline = history(id);
  const probability = sample(id, Date.now()).prediction.failure_probability;
  return {
    id, code: `CNC-${String(id).padStart(2, '0')}`,
    customer_name: [1, 2, 3].includes(id) ? 'Northline Parts' : 'Orion Toolworks',
    status: sampleDispatchMachine(id)?.status ?? (probability >= 0.8 ? 'critical' : probability >= modelThreshold ? 'warning' : 'ok'),
    sim_scenario: timeline[timeline.length - 1].scenario,
    tool_change_seq: sampleToolChanges(id).length,
  };
}

export function changeSampleScenario(id: number, scenario: Scenario): MachineDetail {
  const events = history(id);
  if (events[events.length - 1].scenario !== scenario) events.push({ scenario, at: Date.now() });
  return getSampleMachine(id);
}

export function getSampleTelemetry(id: number, limit: number) {
  const last = Math.max(Math.floor(Date.now() / interval) * interval, sampleToolChanges(id).at(-1) ?? 0);
  const points = Array.from({ length: limit }, (_, index) => sample(id, last - (limit - index - 1) * interval));
  return { readings: points.map((point) => point.reading), predictions: points.map((point) => point.prediction) };
}

export function getSampleRecommendations(id: number): Recommendation[] {
  if (sampleDispatchMachine(id)) return sampleRecommendations().filter((item) => item.machine_id === id);
  const machine = getSampleMachine(id);
  if (machine.status !== 'warning' && machine.status !== 'critical') return [];
  const actions = {
    normal: ['Monitor machine', 'Continue monitoring the telemetry.'],
    overheat: ['Adjust spindle speed', 'Low spindle speed and a small temperature difference reduce cooling.'],
    overload: ['Reduce load', 'High torque and accumulated tool wear increase strain.'],
    power: ['Inspect the drive', 'The estimated power is outside the working range.'],
    wear: ['Replace the tool', 'Tool age is close to the service limit.'],
  } satisfies Record<Scenario, [string, string]>;
  const [action_name, rationale] = actions[machine.sim_scenario];
  return [{
    id: id * 100 + 1, machine_id: id, action_name, rationale,
    priority: machine.status === 'critical' ? 'P1' : 'P2', status: 'proposed',
  }];
}

export function getSampleWorkOrders(id: number): WorkOrder[] {
  history(id);
  return sampleOrders(id);
}
