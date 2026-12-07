import type { Point3 } from './twin-model';

type Surface = { vertices: Point3[]; normal: Point3 };
const epsilon = 0.00001;

function planeDistance([x, y, z]: Point3, [a, b, c]: Point3, [nx, ny, nz]: Point3) {
  return (x - a) * nx + (y - b) * ny + (z - c) * nz;
}

function interpolate([x, y, z]: Point3, [a, b, c]: Point3, fraction: number): Point3 {
  return [x + (a - x) * fraction, y + (b - y) * fraction, z + (c - z) * fraction];
}

function pickPlane(surfaces: readonly Surface[]): number {
  let bestIndex = 0;
  let bestScore = Infinity;
  // Sample a few planes and favor the one that produces fewer SVG fragments.
  const stride = Math.max(1, Math.ceil(surfaces.length / 7));
  for (let index = 0; index < surfaces.length; index += stride) {
    const plane = surfaces[index];
    let split = 0;
    let back = 0;
    let front = 0;
    for (const surface of surfaces) {
      const distances = surface.vertices.map((vertex) => planeDistance(vertex, plane.vertices[0], plane.normal));
      const below = distances.some((distance) => distance < -epsilon);
      const above = distances.some((distance) => distance > epsilon);
      if (above && below) split++;
      else if (below) back++;
      else if (above) front++;
    }
    const score = 6 * split + Math.abs(back - front);
    if (score < bestScore) {
      bestIndex = index;
      bestScore = score;
    }
  }
  return bestIndex;
}

// Each surface faces the orthographic camera. Split any faces crossing its
// plane so the farther fragments are painted first, even where parts overlap.
export function orderSurfaces<T extends Surface>(surfaces: readonly T[]): T[] {
  if (surfaces.length < 2) return [...surfaces];
  const plane = surfaces[pickPlane(surfaces)];

  const far: T[] = [];
  const near: T[] = [];
  const coplanar = [plane];
  for (const surface of surfaces) {
    if (surface === plane) continue;
    const distances = surface.vertices.map((vertex) => planeDistance(vertex, plane.vertices[0], plane.normal));
    const crossesBack = distances.some((distance) => distance < -epsilon);
    const crossesFront = distances.some((distance) => distance > epsilon);
    if (!crossesBack) {
      (crossesFront ? near : coplanar).push(surface);
      continue;
    }
    if (!crossesFront) {
      far.push(surface);
      continue;
    }

    const backVertices: Point3[] = [];
    const frontVertices: Point3[] = [];
    surface.vertices.forEach((start, index) => {
      const endIndex = (index + 1) % surface.vertices.length;
      const startDistance = distances[index];
      const endDistance = distances[endIndex];
      if (startDistance <= epsilon) backVertices.push(start);
      if (startDistance >= -epsilon) frontVertices.push(start);
      if ((startDistance < -epsilon && endDistance > epsilon) || (startDistance > epsilon && endDistance < -epsilon)) {
        const crossing = interpolate(start, surface.vertices[endIndex], startDistance / (startDistance - endDistance));
        backVertices.push(crossing);
        frontVertices.push(crossing);
      }
    });
    far.push({ ...surface, vertices: backVertices });
    near.push({ ...surface, vertices: frontVertices });
  }
  return [...orderSurfaces(far), ...coplanar, ...orderSurfaces(near)];
}
