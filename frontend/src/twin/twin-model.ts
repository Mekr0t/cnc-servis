export type Point3 = [number, number, number];
export type Axis = 'x' | 'y' | 'z';

type Box = { kind: 'box'; center: Point3; size: Point3; color: string };
type Cylinder = {
  kind: 'cylinder'; center: Point3; radii: [top: number, bottom: number];
  height: number; color: string; axis: Axis;
};
export type Part = Box | Cylinder;

export type TwinModel = {
  id: string;
  label: string;
  parts: readonly Part[];
  spindle: { center: Point3; axis: 'y' | 'z'; scale: number };
};

const frame = '#28434c';
const enamel = '#8aa5aa';
const steel = '#9babad';
const bright = '#d4dcdc';
const recess = '#192c32';

function box(center: Point3, size: Point3, color = steel): Box {
  return { kind: 'box', center, size, color };
}

function boxBetween([left, bottom, back]: Point3, [right, top, front]: Point3, color = steel): Box {
  return box(
    [(left + right) / 2, (bottom + top) / 2, (back + front) / 2],
    [right - left, top - bottom, front - back],
    color,
  );
}

function cylinder(center: Point3, radius: number, height: number, color = steel, axis: Axis = 'y'): Cylinder {
  return { kind: 'cylinder', center, radii: [radius, radius], height, color, axis };
}

const bedTop = 0.51;
const tableTop = 0.785;

function base(width: number, depth: number): Part[] {
  return [
    ...[-1, 1].flatMap((side) => [-1, 1].map((end) =>
      box([side * (width / 2 - 0.5), 0.07, end * (depth / 2 - 0.55)], [0.55, 0.14, 0.42], recess))),
    box([0, 0.27, 0], [width, 0.26, depth], frame),
    box([0, (0.4 + bedTop) / 2, 0], [width - 0.16, bedTop - 0.4, depth - 0.12]),
  ];
}

function consoleAt(x: number, y: number, mountingFace: number, scale: number): Part[] {
  const plateDepth = 0.05;
  const front = mountingFace + plateDepth;
  return [
    box([x, y, mountingFace + plateDepth / 2], [0.84 * scale, 0.28 * scale, plateDepth], recess),
    box([x - 0.13 * scale, y, front + 0.004], [0.42 * scale, 0.14 * scale, 0.008], '#608982'),
    ...[0, 1, 2].map((key) => box([x + (0.12 + key * 0.085) * scale, y, front + 0.006],
      [0.05 * scale, 0.067 * scale, 0.012], bright)),
  ];
}

function table(x: number, z: number, width: number, depth: number): Part[] {
  const halfGroove = 0.022;
  const grooves = [-0.32, -0.16, 0, 0.16, 0.32].map((lane) => lane * depth);
  const starts = [-depth / 2, ...grooves.map((lane) => lane + halfGroove)];
  const ends = [...grooves.map((lane) => lane - halfGroove), depth / 2];
  return [
    box([x, (bedTop + 0.64) / 2, z], [width - 0.18, 0.64 - bedTop, depth - 0.13], frame),
    box([x, 0.69, z], [width, 0.1, depth]),
    ...grooves.map((lane) => box([x, 0.7425, z + lane], [width, 0.005, halfGroove * 2], frame)),
    ...starts.map((start, i) => box([x, (0.74 + tableTop) / 2, z + (start + ends[i]) / 2],
      [width, tableTop - 0.74, ends[i] - start])),
  ];
}

function vise(x: number, z: number, scale = 1): Part[] {
  const jawBase = tableTop + 0.075 * scale;
  return [
    box([x, (tableTop + jawBase) / 2, z], [1.32 * scale, jawBase - tableTop, 0.78 * scale], frame),
    ...[-1, 1].map((side) => box([x + side * 0.485 * scale, jawBase + 0.09 * scale, z],
      [0.18 * scale, 0.18 * scale, 0.69 * scale])),
    box([x, jawBase + 0.1 * scale, z], [0.79 * scale, 0.2 * scale, 0.54 * scale], bright),
  ];
}

const verticalTool: Point3 = [0.52, 2.28, 0.14];
const vertical: TwinModel = {
  id: 'VMC 850',
  label: 'Vertical machining center',
  spindle: { center: verticalTool, axis: 'y', scale: 1 },
  parts: [
    ...base(4.45, 2.65),
    boxBetween([-1.87, bedTop, -0.97], [-0.95, 2.37, 0.22], frame),
    boxBetween([-1.72, 1.74, 0.22], [-1.10, 2.37, 0.27], enamel),
    ...[-1.6, -1.22].map((x) => box([x, 2.055, 0.285], [0.045, 0.63, 0.03])),
    boxBetween([-1.87, 2.37, -0.97], [0.99, 2.77, 0.68], enamel),
    boxBetween([-1.80, 2.77, -0.90], [0.92, 2.82, 0.61], bright),
    boxBetween([0.10, verticalTool[1], -0.26], [0.94, 2.37, 0.54], frame),
    boxBetween([-1.75, 1.16, 0.22], [-1.07, 1.57, 0.34], enamel),
    ...consoleAt(-1.41, 1.37, 0.34, 0.68),
    ...table(verticalTool[0], verticalTool[2], 2.06, 1.68),
    ...vise(verticalTool[0], verticalTool[2]),
  ],
};

const gantryTool: Point3 = [0, 2.51, 0.24];
const fiveAxis: TwinModel = {
  id: '5AX 650',
  label: 'Five-axis machining center',
  spindle: { center: gantryTool, axis: 'y', scale: 0.96 },
  parts: [
    ...base(4.6, 3.0),
    boxBetween([-2.08, bedTop, -1.38], [2.08, 2.76, -1.16], frame),
    ...[-1.85, 1.85].map((x) => box([x, (bedTop + 2.76) / 2, -0.265], [0.46, 2.76 - bedTop, 1.79], enamel)),
    boxBetween([-2.08, 2.76, -1.38], [2.08, 3.06, 0.63], enamel),
    boxBetween([-2.01, 3.06, -1.31], [2.01, 3.11, 0.56], bright),
    boxBetween([-0.43, gantryTool[1], -0.17], [0.43, 2.76, 0.63], frame),
    ...consoleAt(1.85, 2.07, 0.63, 0.48),
    boxBetween([-1.32, bedTop, -0.585], [1.32, 0.75, 1.065], frame),
    ...[-1, 1].flatMap((side) => [
      box([side * 0.98, 0.905, 0.24], [0.38, 0.31, 0.82], enamel),
      cylinder([side * 0.98, 1.08, 0.24], 0.29, 0.44, steel, 'x'),
      cylinder([side * 1.22, 1.08, 0.24], 0.19, 0.04, bright, 'x'),
    ]),
    cylinder([0, 1.08, 0.24], 0.17, 1.56, frame, 'x'),
    cylinder([0, 1.155, 0.24], 0.60, 0.17, frame),
    cylinder([0, 1.2775, 0.24], 0.66, 0.075, steel),
    cylinder([0, 1.3275, 0.24], 0.50, 0.025, bright),
    boxBetween([-0.29, 1.34, 0], [0.29, 1.50, 0.48], bright),
  ],
};

const horizontalTool: Point3 = [0.25, 1.62, -0.79];
const horizontal: TwinModel = {
  id: 'HMC 500',
  label: 'Horizontal machining center',
  spindle: { center: horizontalTool, axis: 'z', scale: 0.92 },
  parts: [
    ...base(4.55, 3.15),
    boxBetween([-2.06, bedTop, -1.44], [2.06, 2.58, -1.12], frame),
    boxBetween([-2.06, bedTop, -1.12], [-1.36, 2.58, 0.28], enamel),
    boxBetween([-2.06, 2.58, -1.44], [2.06, 2.86, 0.17], enamel),
    boxBetween([-1.99, 2.86, -1.37], [1.99, 2.91, 0.10], bright),
    ...[-0.23, 0.73].map((x) => box([x, 1.65, -1.0825], [0.075, 1.48, 0.075])),
    boxBetween([-0.28, 1.22, -1.045], [0.78, 2.02, horizontalTool[2]], enamel),
    ...consoleAt(-1.71, 2.1, 0.28, 0.68),
    ...table(horizontalTool[0], 0.65, 2.4, 1.52),
    cylinder([horizontalTool[0], (tableTop + 0.92) / 2, 0.65], 0.64, 0.92 - tableTop, frame),
    cylinder([horizontalTool[0], 0.94, 0.65], 0.58, 0.04, steel),
    boxBetween([-0.12, 0.96, 0.535], [0.62, 1.99, 0.9], frame),
    boxBetween([-0.01, 1.46, 0.175], [0.51, 1.78, 0.535], bright),
    boxBetween([-0.12, 1.43, 0.25], [-0.01, 1.815, 0.535]),
    boxBetween([0.51, 1.43, 0.25], [0.62, 1.815, 0.535]),
  ],
};

const compactTool: Point3 = [0.12, 1.80, 0.17];
const compactX = compactTool[0];
const compact: TwinModel = {
  id: 'CM 400',
  label: 'Compact milling machine',
  spindle: { center: compactTool, axis: 'y', scale: 0.68 },
  parts: [
    ...base(3.1, 2.12),
    box([compactX, 1.20, -0.61], [0.66, 1.38, 0.62], frame),
    box([compactX, 1.28, -0.275], [0.46, 1.22, 0.05], enamel),
    ...[-0.17, 0.17].map((offset) => box([compactX + offset, 1.28, -0.235], [0.044, 1.10, 0.03])),
    boxBetween([compactX - 0.56, 1.89, -0.92], [compactX + 0.56, 2.17, 0.45], '#779894'),
    box([compactX, (compactTool[1] + 1.89) / 2, compactTool[2]], [0.5, 1.89 - compactTool[1], 0.48], frame),
    cylinder([compactX, 2.19, -0.18], 0.29, 0.04, steel),
    cylinder([compactX, 2.415, -0.18], 0.225, 0.41, frame),
    ...[2.26, 2.335, 2.41, 2.485, 2.56].map((y) => cylinder([compactX, y, -0.18], 0.251, 0.025)),
    cylinder([compactX, 2.6525, -0.18], 0.203, 0.065, '#779894'),
    ...consoleAt(-0.94, 0.27, 1.06, 0.65),
    ...table(compactX, 0.30, 1.52, 0.98),
    ...vise(compactX, compactTool[2], 0.74),
  ],
};

const generic: TwinModel = { ...vertical, id: 'generic', label: 'Generic milling machine' };
const models = [vertical, fiveAxis, horizontal, compact];

export function getTwinModel(model?: string | null): TwinModel {
  const key = typeof model === 'string' ? model.trim().toUpperCase() : undefined;
  return models.find((profile) => profile.id === key) ?? generic;
}

export function orient([x, y, z]: Point3, axis: Axis): Point3 {
  switch (axis) {
    case 'x': return [y, -x, z];
    case 'z': return [x, z, -y];
    default: return [x, y, z];
  }
}

export function axisRotation(axis: Axis): Point3 {
  switch (axis) {
    case 'x': return [0, 0, -Math.PI / 2];
    case 'z': return [-Math.PI / 2, 0, 0];
    default: return [0, 0, 0];
  }
}

// Spindle parts are measured from the mounting face along the local tool axis.
export const spindleParts: readonly {
  y: number; radii: [number, number]; height: number; color: string; glow?: boolean;
}[] = [
  { y: -0.17, radii: [0.34, 0.31], height: 0.34, color: steel },
  { y: -0.355, radii: [0.33, 0.33], height: 0.06, color: frame },
  { y: -0.403, radii: [0.295, 0.295], height: 0.042, color: frame, glow: true },
  { y: -0.487, radii: [0.215, 0.14], height: 0.13, color: bright },
];

export const toolPart = {
  y: -0.762, radii: [0.105, 0.093] as [number, number], height: 0.44,
};

export function spindleGlow(heat: number, coolingLimited: boolean) {
  return coolingLimited || heat >= 0.25 ? '#f2772d' : '#189885';
}
