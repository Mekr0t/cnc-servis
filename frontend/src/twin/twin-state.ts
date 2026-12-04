import type { Reading, Recommendation } from '@/api/machine-detail-contract';
import { HDF_DELTA_T_K } from '@/lib/telemetry-limits';
import { TOOL_LIFE_MIN } from '@/lib/what-if-limits';

export type TwinReading = Pick<Reading, 'air_temp_k' | 'process_temp_k' | 'rotational_speed_rpm' | 'tool_wear_min'>;
export type TwinPriority = Recommendation['priority'];
const celsiusOffset = 273.15;
const displaySpeedScale = 16;

const clamp = (value: number) => Math.min(1, Math.max(0, value));

export function highestPriority(items: readonly { priority: TwinPriority }[]): TwinPriority | null {
  return items.reduce<TwinPriority | null>((highest, item) =>
    highest === null || item.priority < highest ? item.priority : highest, null);
}

export function describeTwin(reading: TwinReading, priority: TwinPriority | null | undefined, spindleAvailable: boolean) {
  const rpm = Math.max(0, reading.rotational_speed_rpm);
  const wear = Math.max(0, reading.tool_wear_min);
  const wearRatio = clamp(wear / TOOL_LIFE_MIN);
  const process = reading.process_temp_k - celsiusOffset;
  const delta = Number((reading.process_temp_k - reading.air_temp_k).toFixed(2));
  const heat = Math.max(clamp((HDF_DELTA_T_K - delta) / 2), clamp((process - 37) / 4));
  return {
    rpm, wear, process, delta, heat,
    coolingLimited: delta < HDF_DELTA_T_K,
    toolColor: 'hsl(' + Math.round(120 * (1 - wearRatio)) + ', 66%, 42%)',
    toolState: wear === 0 ? 'New tool' : wear >= TOOL_LIFE_MIN ? 'Service due' : 'In service',
    revolutionsPerSecond: spindleAvailable ? rpm / (60 * displaySpeedScale) : 0,
    urgent: priority === 'P1' || priority === 'P2' ? priority : null,
  };
}

export type TwinState = ReturnType<typeof describeTwin>;
