import type { WhatIfInput } from '@/api/what-if';

export const POWER_MIN_W = 3_500;
export const POWER_MAX_W = 9_000;
export const TOOL_LIFE_MIN = 200;
export const STRAIN_LIMITS = { L: 11_000, M: 12_000, H: 13_000 } satisfies Record<WhatIfInput['quality_variant'], number>;
