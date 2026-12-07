import { useMemo } from 'react';
import { orderSurfaces } from './twin-depth';
import { orient, spindleGlow, spindleParts, toolPart, type Part, type Point3, type TwinModel } from './twin-model';
import type { TwinState } from './twin-state';

const sinElevation = 0.31;
const cosElevation = Math.sqrt(1 - sinElevation ** 2);
const camera: Point3 = [0.6 * cosElevation, sinElevation, 0.8 * cosElevation];
const light: Point3 = [0.37, 0.88, 0.28];
const unit = 74;

const add = ([x, y, z]: Point3, [a, b, c]: Point3): Point3 => [x + a, y + b, z + c];
const sub = ([x, y, z]: Point3, [a, b, c]: Point3): Point3 => [x - a, y - b, z - c];
const dot = ([x, y, z]: Point3, [a, b, c]: Point3) => x * a + y * b + z * c;

function project([x, y, z]: Point3): string {
  const horizontal = 320 + unit * (0.8 * x - 0.6 * z);
  const vertical = 267 + unit * ((0.6 * x + 0.8 * z) * sinElevation - y * cosElevation);
  return `${horizontal.toFixed(2)},${vertical.toFixed(2)}`;
}

type Face = { vertices: Point3[]; normal: Point3; color: string; brightness: number; cutterPhase?: number };

function visibleFace(vertices: Point3[], color: string, cutterPhase?: number): Face[] {
  const [a, b, c] = vertices;
  const [x, y, z] = sub(b, a);
  const [u, v, w] = sub(c, a);
  const normal: Point3 = [y * w - z * v, z * u - x * w, x * v - y * u];
  if (dot(normal, camera) <= 0.00001) return [];
  const length = Math.hypot(...normal);
  const unitNormal: Point3 = [normal[0] / length, normal[1] / length, normal[2] / length];
  const brightness = 0.7 + 0.33 * Math.max(0, dot(unitNormal, light));
  return [{ vertices, normal: unitNormal, color, brightness, cutterPhase }];
}

function partFaces(part: Part): Face[] {
  if (part.kind === 'box') {
    const [x, y, z] = part.size.map((value) => value / 2);
    const corners: Point3[] = [
      [-x, -y, -z], [x, -y, -z], [x, -y, z], [-x, -y, z],
      [-x, y, -z], [x, y, -z], [x, y, z], [-x, y, z],
    ];
    return [[3, 2, 6, 7], [2, 1, 5, 6], [7, 6, 5, 4]].flatMap((side) =>
      visibleFace(side.map((index) => add(part.center, corners[index])), part.color));
  }
  const segments = 16;
  const ring = (radius: number, y: number) => Array.from({ length: segments }, (_, index) => {
    const angle = 2 * Math.PI * index / segments;
    return add(part.center, orient([Math.cos(angle) * radius, y, Math.sin(angle) * radius], part.axis));
  });
  const top = ring(part.radii[0], part.height / 2);
  const bottom = ring(part.radii[1], -part.height / 2);
  const sides = top.flatMap((vertex, index) => {
    const next = (index + 1) % segments;
    const phase = part.color === 'tool' ? index / segments : undefined;
    return visibleFace([bottom[index], vertex, top[next], bottom[next]], part.color, phase);
  });
  return [...sides, ...visibleFace(top.slice().reverse(), part.color), ...visibleFace(bottom, part.color)];
}

function shade(color: string, brightness: number): string {
  if (!color.startsWith('#')) return color;
  const rgb = color.slice(1).match(/.{2}/g)?.map((channel) => Math.min(255, Math.round(parseInt(channel, 16) * brightness)));
  return rgb ? `rgb(${rgb.join(' ')})` : color;
}

function mountedPoint(model: TwinModel, [x, y, z]: Point3) {
  const { center, scale, axis } = model.spindle;
  return add(center, orient([x * scale, y * scale, z * scale], axis));
}

const ghostGrid: Point3[][] = [
  ...[-3, -2.5, -2, -1.5, -1, -0.5, 0, 0.5, 1, 1.5, 2, 2.5, 3].map((x): Point3[] => [[x, 0, -2.4], [x, 0, 2.4]]),
  ...[-2.4, -1.8, -1.2, -0.6, 0, 0.6, 1.2, 1.8, 2.4].map((z): Point3[] => [[-3, 0, z], [3, 0, z]]),
];

export function TwinDiagram({ model, state, motion }: { model: TwinModel; state: TwinState; motion: boolean }) {
  const faces = useMemo(() => {
    const { axis, scale } = model.spindle;
    const cylinders = [...spindleParts.map(({ glow, ...part }) => ({
      ...part, color: glow ? 'glow' : part.color,
    })), { ...toolPart, color: 'tool' }];
    return orderSurfaces([
      ...model.parts.flatMap(partFaces),
      ...cylinders.flatMap(({ y, radii, height, color }) => partFaces({
        kind: 'cylinder', center: mountedPoint(model, [0, y, 0]),
        radii: [radii[0] * scale, radii[1] * scale], height: height * scale, axis, color,
      })),
    ]).map((face) => ({
      points: face.vertices.map(project).join(' '), color: face.color, brightness: face.brightness,
      phase: face.cutterPhase,
    }));
  }, [model]);
  const glow = spindleGlow(state.heat, state.coolingLimited);
  const turnDuration = motion && state.revolutionsPerSecond > 0
    ? Math.max(0.35, 1 / state.revolutionsPerSecond) : null;
  const warning = Array.from({ length: 24 }, (_, index) => {
    const angle = index * 2 * Math.PI / 24;
    return project(mountedPoint(model, [0.46 * Math.cos(angle), -0.4, 0.46 * Math.sin(angle)]));
  });
  return (
    <svg className="twin-diagram" viewBox="0 0 640 390" aria-hidden="true">
      <g fill="none" stroke="#c4d2d3" strokeWidth="1">
        {ghostGrid.map((line) => {
          const points = line.map(project).join(' ');
          return <polyline key={points} points={points} />;
        })}
      </g>
      {faces.map((face, index) => {
        const isCutter = face.color === 'tool';
        const duration = face.phase === undefined ? null : turnDuration;
        const color = isCutter ? state.toolColor : face.color === 'glow' ? glow : shade(face.color, face.brightness);
        return <polygon key={index} points={face.points} fill={color} stroke={color} strokeWidth=".65"
          strokeLinejoin="round" vectorEffect="non-scaling-stroke" paintOrder="stroke fill"
          className={duration === null ? undefined : 'twin-cutter-sheen'}
          style={isCutter ? {
            filter: `brightness(${face.brightness})`,
            ...(duration !== null && face.phase !== undefined ? {
              animationDuration: `${duration}s`,
              animationDelay: `${-face.phase * duration}s`,
            } : {}),
          } : undefined} />;
      })}
      {state.urgent && <polygon points={warning.join(' ')} className={motion ? 'twin-warning-motion' : undefined}
        fill="none" stroke="#ac352c" strokeWidth="2.6" strokeDasharray="5 3" />}
    </svg>
  );
}
