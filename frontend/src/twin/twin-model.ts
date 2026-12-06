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

function cylinder(center: Point3, radius: number, height: number, color = steel, axis: Axis = 'y'): Cylinder {
  return { kind: 'cylinder', center, radii: [radius, radius], height, color, axis };
}

function base(width: number, depth: number): Part[] {
  return [
    ...[-1, 1].flatMap((side) => [-1, 1].map((end) =>
      box([side * (width / 2 - 0.5), 0.07, end * (depth / 2 - 0.55)], [0.55, 0.14, 0.42], recess))),
    box([0, 0.27, 0], [width, 0.26, depth], frame),
    box([0, 0.455, 0], [width - 0.16, 0.11, depth - 0.12]),
  ];
}

function consoleAt(x: number, y: number, z: number, scale = 1): Part[] {
  return [
    box([x, y, z], [0.84 * scale, 0.28 * scale, 0.05], recess),
    box([x - 0.13 * scale, y, z + 0.028], [0.42 * scale, 0.14 * scale, 0.012], '#608982'),
    ...[0, 1, 2].map((key) => box([x + (0.12 + key * 0.085) * scale, y, z + 0.028], [0.04, 0.05, 0.012], bright)),
  ];
}

function table(x: number, z: number, width: number, depth: number): Part[] {
  const halfGroove = 0.022;
  const grooves = [-0.32, -0.16, 0, 0.16, 0.32].map((lane) => lane * depth);
  const starts = [-depth / 2, ...grooves.map((lane) => lane + halfGroove)];
  const ends = [...grooves.map((lane) => lane - halfGroove), depth / 2];
  return [
    box([x, 0.575, z], [width - 0.18, 0.13, depth - 0.13], frame),
    box([x, 0.69, z], [width, 0.1, depth]),
    ...grooves.map((lane) => box([x, 0.7425, z + lane], [width, 0.005, halfGroove * 2], frame)),
    ...starts.map((start, i) => box([x, 0.7625, z + (start + ends[i]) / 2],
      [width, 0.045, ends[i] - start])),
  ];
}

function vise(x: number, z: number, scale = 1): Part[] {
  return [
    box([x, 0.8225, z], [1.32 * scale, 0.075, 0.78 * scale], frame),
    ...[-1, 1].map((side) => box([x + side * 0.485 * scale, 0.95, z], [0.18 * scale, 0.18, 0.69 * scale])),
    box([x, 0.96, z], [0.79 * scale, 0.2, 0.54 * scale], bright),
  ];
}

const vertical: TwinModel = {
  id: 'VMC 850',
  label: 'Vertical machining center',
  spindle: { center: [0.52, 2.25, 0.12], axis: 'y', scale: 1 },
  parts: [
    ...base(4.45, 2.65),
    box([-1.42, 1.545, -0.38], [0.9, 2.07, 1.15], frame),
    box([-1.42, 1.59, 0.215], [0.54, 1.72, 0.05], enamel),
    ...[-1.59, -1.25].map((x) => box([x, 1.59, 0.25], [0.04, 1.57, 0.035])),
    box([-0.48, 2.53, 0.05], [2.76, 0.54, 1.35], enamel),
    box([-0.48, 2.81, 0.05], [2.7, 0.05, 1.29], bright),
    box([0.52, 2.22, 0.12], [0.82, 0.08, 0.83], frame),
    box([-1.42, 1.875, 0.27], [0.61, 0.43, 0.145], frame),
    ...consoleAt(-1.42, 1.9, 0.349, 0.63),
    ...table(0.52, 0.12, 2.06, 1.68),
    ...vise(0.52, 0.12),
  ],
};

const fiveAxis: TwinModel = {
  id: '5AX 650',
  label: 'Five-axis machining center',
  spindle: { center: [0, 2.48, 0.08], axis: 'y', scale: 0.96 },
  parts: [
    ...base(4.6, 3.0),
    box([0, 1.685, -1.24], [4.1, 2.35, 0.27], frame),
    ...[-1.87, 1.87].map((x) => box([x, 1.625, -0.43], [0.45, 2.23, 1.9], enamel)),
    box([0, 2.84, -0.43], [4.19, 0.48, 1.72], enamel),
    box([0, 3.105, -0.43], [4.12, 0.05, 1.68], bright),
    box([0, 2.535, 0.08], [0.82, 0.13, 0.78], frame),
    ...consoleAt(1.37, 2.85, 0.45, 0.86),
    box([0, 0.625, 0.24], [2.64, 0.23, 1.65], frame),
    ...[-1, 1].flatMap((side) => [
      box([side * 0.94, 0.98, 0.24], [0.33, 0.48, 1.0], enamel),
      cylinder([side * 0.94, 1.14, 0.24], 0.33, 0.44, steel, 'x'),
      cylinder([side * 1.17, 1.14, 0.24], 0.2, 0.035, bright, 'x'),
    ]),
    cylinder([0, 1.022, 0.19], 0.72, 0.2, frame),
    cylinder([0, 1.14, 0.19], 0.63, 0.065, steel),
    cylinder([0, 1.18, 0.19], 0.49, 0.024, bright),
    box([0, 1.287, 0.12], [0.58, 0.19, 0.49], bright),
  ],
};

const horizontal: TwinModel = {
  id: 'HMC 500',
  label: 'Horizontal machining center',
  spindle: { center: [0.25, 1.62, -0.79], axis: 'z', scale: 0.92 },
  parts: [
    ...base(4.55, 3.15),
    box([0, 1.61, -1.28], [4.13, 2.2, 0.32], frame),
    box([-1.65, 1.625, -0.59], [0.58, 2.23, 1.78], enamel),
    box([0, 2.78, -0.69], [4.17, 0.27, 1.48], enamel),
    box([0, 2.93, -0.69], [4.1, 0.045, 1.42], bright),
    ...[-0.24, 0.74].map((x) => box([x, 1.65, -1.093], [0.075, 1.48, 0.065])),
    box([0.25, 1.62, -0.97], [1.03, 0.8, 0.36], enamel),
    ...consoleAt(-1.56, 2.12, 0.33, 0.72),
    ...table(0.25, 0.65, 2.4, 1.52),
    cylinder([0.25, 0.8525, 0.62], 0.65, 0.135, frame),
    cylinder([0.25, 0.94, 0.62], 0.56, 0.04, steel),
    box([0.25, 1.215, 0.62], [0.83, 0.51, 0.49], frame),
    box([0.25, 1.62, 0.57], [0.55, 0.30, 0.48], bright),
    ...[-0.35, 0.35].map((side) => box([0.25 + side, 1.595, 0.59], [0.15, 0.25, 0.42])),
  ],
};

const compactCenter = 0.12;
const compact: TwinModel = {
  id: 'CM 400',
  label: 'Compact milling machine',
  spindle: { center: [compactCenter, 1.8, 0.17], axis: 'y', scale: 0.68 },
  parts: [
    ...base(3.1, 2.12),
    box([compactCenter, 1.19, -0.6], [0.66, 1.36, 0.61], frame),
    box([compactCenter, 1.28, -0.272], [0.46, 1.24, 0.055], enamel),
    ...[-0.17, 0.17].map((offset) => box([compactCenter + offset, 1.27, -0.235], [0.044, 1.13, 0.034])),
    box([compactCenter, 1.985, -0.15], [1.12, 0.37, 1.02], '#779894'),
    box([compactCenter, 1.815, 0.17], [0.5, 0.12, 0.44], frame),
    cylinder([compactCenter, 2.19, -0.18], 0.29, 0.04, steel),
    cylinder([compactCenter, 2.415, -0.18], 0.225, 0.41, frame),
    ...[2.26, 2.335, 2.41, 2.485, 2.56].map((y) => cylinder([compactCenter, y, -0.18], 0.251, 0.025)),
    cylinder([compactCenter, 2.635, -0.18], 0.203, 0.065, '#779894'),
    ...consoleAt(-0.94, 0.295, 1.079, 0.65),
    ...table(compactCenter, 0.23, 1.52, 1.06),
    ...vise(compactCenter, 0.17, 0.74),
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
