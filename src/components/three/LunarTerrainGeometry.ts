import * as THREE from 'three';

export interface CraterDef {
  x: number;
  z: number;
  r: number;
  depth: number;
  rimHeight: number;
}

// Deterministic crater distribution for demonstration lunar landscape
export const DEMO_CRATERS: CraterDef[] = [
  { x: -5.4, z: -3.2, r: 2.3, depth: 0.58, rimHeight: 0.19 },
  { x: 4.8, z: 2.9, r: 2.0, depth: 0.52, rimHeight: 0.16 },
  { x: 1.6, z: -4.6, r: 1.6, depth: 0.42, rimHeight: 0.14 },
  { x: -3.8, z: 4.2, r: 1.45, depth: 0.36, rimHeight: 0.12 },
  { x: 6.2, z: -2.4, r: 1.3, depth: 0.34, rimHeight: 0.11 },
  { x: -1.1, z: -2.1, r: 0.85, depth: 0.22, rimHeight: 0.08 },
  { x: 3.1, z: -0.9, r: 0.72, depth: 0.18, rimHeight: 0.06 },
  { x: -2.9, z: 0.2, r: 0.68, depth: 0.17, rimHeight: 0.06 },
  { x: 0.3, z: 3.8, r: 1.15, depth: 0.29, rimHeight: 0.1 },
  { x: -6.8, z: 1.5, r: 1.85, depth: 0.46, rimHeight: 0.15 },
  { x: 5.5, z: -5.4, r: 2.1, depth: 0.54, rimHeight: 0.17 },
  { x: -0.4, z: -6.1, r: 1.7, depth: 0.44, rimHeight: 0.14 },
  { x: 2.2, z: 5.1, r: 1.2, depth: 0.3, rimHeight: 0.1 },
  { x: -4.4, z: -6.2, r: 1.55, depth: 0.38, rimHeight: 0.12 },
];

export const DEMO_BOULDERS: Array<{ x: number; z: number; scale: number; rot: number }> = [
  { x: -1.45, z: 2.1, scale: 0.16, rot: 0.4 },
  { x: -1.7, z: 1.85, scale: 0.12, rot: 1.2 },
  { x: 2.2, z: -0.4, scale: 0.22, rot: 2.1 },
  { x: 2.85, z: -1.15, scale: 0.18, rot: 0.9 },
  { x: 0.75, z: -2.85, scale: 0.26, rot: 1.7 },
  { x: 0.15, z: -3.4, scale: 0.21, rot: 2.8 },
  { x: 0.65, z: -3.25, scale: 0.19, rot: 0.3 },
  { x: -3.2, z: -1.5, scale: 0.24, rot: 1.1 },
  { x: 3.9, z: 1.6, scale: 0.2, rot: 2.4 },
  { x: -0.9, z: 0.6, scale: 0.11, rot: 0.7 },
  { x: 1.25, z: 1.8, scale: 0.15, rot: 1.9 },
  { x: -4.1, z: 2.7, scale: 0.28, rot: 0.5 },
];

function hash2D(x: number, z: number): number {
  const s = Math.sin(x * 127.1 + z * 311.7) * 43758.5453123;
  return s - Math.floor(s);
}

function smoothNoise(x: number, z: number): number {
  const ix = Math.floor(x);
  const iz = Math.floor(z);
  const fx = x - ix;
  const fz = z - iz;
  const ux = fx * fx * (3 - 2 * fx);
  const uz = fz * fz * (3 - 2 * fz);
  const a = hash2D(ix, iz);
  const b = hash2D(ix + 1, iz);
  const c = hash2D(ix, iz + 1);
  const d = hash2D(ix + 1, iz + 1);
  return a + (b - a) * ux + (c - a) * uz + (a - b - c + d) * ux * uz;
}

export function sampleLunarHeight(x: number, z: number): number {
  // Multi-octave rolling mare relief
  let h =
    (smoothNoise(x * 0.22 + 3.1, z * 0.22 - 1.7) - 0.5) * 0.65 +
    (smoothNoise(x * 0.58 - 2.3, z * 0.58 + 4.4) - 0.5) * 0.24 +
    (smoothNoise(x * 1.45 + 7.2, z * 1.45 - 6.1) - 0.5) * 0.08 +
    (smoothNoise(x * 3.8, z * 3.8) - 0.5) * 0.025;

  // Keep Site Alpha (-2.2, 1.4) relatively flat for realistic site contrast
  const alphaDist = Math.hypot(x + 2.2, z - 1.4);
  const flatten = THREE.MathUtils.clamp(1.0 - Math.exp(-(alphaDist * alphaDist) / 1.8), 0.25, 1.0);
  h *= flatten;

  // Apply craters
  for (let i = 0; i < DEMO_CRATERS.length; i++) {
    const c = DEMO_CRATERS[i];
    const dist = Math.hypot(x - c.x, z - c.z);
    const d = dist / c.r;
    if (d < 1.85) {
      if (d < 1.0) {
        const bowl = Math.pow(1.0 - d * d, 1.35);
        h -= bowl * c.depth;
      }
      const rim = Math.exp(-Math.pow(d - 1.02, 2) / 0.045);
      h += rim * c.rimHeight;
    }
  }

  return h;
}

export function sampleLunarSlopeDeg(x: number, z: number): number {
  const eps = 0.14;
  const hx1 = sampleLunarHeight(x + eps, z);
  const hx0 = sampleLunarHeight(x - eps, z);
  const hz1 = sampleLunarHeight(x, z + eps);
  const hz0 = sampleLunarHeight(x, z - eps);
  const dx = (hx1 - hx0) / (2 * eps);
  const dz = (hz1 - hz0) / (2 * eps);
  const grad = Math.hypot(dx, dz);
  return THREE.MathUtils.radToDeg(Math.atan(grad));
}

export type TerrainOverlayMode = 'terrain' | 'elevation' | 'slope' | 'hazards';

export function buildLunarTerrainGeometry(
  size = 18,
  segments = 150,
  mode: TerrainOverlayMode = 'terrain'
): THREE.BufferGeometry {
  const geo = new THREE.PlaneGeometry(size, size, segments, segments);
  geo.rotateX(-Math.PI / 2);

  const pos = geo.attributes.position;
  const count = pos.count;
  const colors = new Float32Array(count * 3);

  let minH = Infinity;
  let maxH = -Infinity;
  const heights = new Float32Array(count);

  for (let i = 0; i < count; i++) {
    const x = pos.getX(i);
    const z = pos.getZ(i);
    const y = sampleLunarHeight(x, z);
    pos.setY(i, y);
    heights[i] = y;
    if (y < minH) minH = y;
    if (y > maxH) maxH = y;
  }

  const range = Math.max(0.001, maxH - minH);
  const c = new THREE.Color();

  for (let i = 0; i < count; i++) {
    const x = pos.getX(i);
    const z = pos.getZ(i);
    const y = heights[i];
    const normH = (y - minH) / range;
    const slope = sampleLunarSlopeDeg(x, z);

    if (mode === 'terrain') {
      // Natural lunar basaltic regolith shading with subtle cool highlights
      const shade = 0.28 + normH * 0.34 + (hash2D(x * 7.3, z * 7.3) - 0.5) * 0.04;
      c.setRGB(shade * 0.94, shade * 0.97, shade * 1.04);
    } else if (mode === 'elevation') {
      // Deep midnight navy -> electric cyan -> pale silver peak
      if (normH < 0.45) {
        c.lerpColors(new THREE.Color('#091326'), new THREE.Color('#0891b2'), normH / 0.45);
      } else if (normH < 0.78) {
        c.lerpColors(new THREE.Color('#0891b2'), new THREE.Color('#22d3ee'), (normH - 0.45) / 0.33);
      } else {
        c.lerpColors(new THREE.Color('#22d3ee'), new THREE.Color('#e2e8f0'), (normH - 0.78) / 0.22);
      }
    } else if (mode === 'slope') {
      // Safe flat cyan-slate (<6 deg), moderate blue-violet (6-12 deg), hazard amber (>12 deg)
      if (slope < 6) {
        c.lerpColors(new THREE.Color('#0f2438'), new THREE.Color('#06b6d4'), slope / 6);
      } else if (slope < 13) {
        c.lerpColors(new THREE.Color('#06b6d4'), new THREE.Color('#8b5cf6'), (slope - 6) / 7);
      } else {
        c.lerpColors(new THREE.Color('#f59e0b'), new THREE.Color('#ef4444'), Math.min(1, (slope - 13) / 10));
      }
    } else {
      // Hazards overlay: muted regolith + bright amber/red crater rim & steep slope highlights
      const base = 0.19 + normH * 0.16;
      if (slope > 11.5) {
        c.lerpColors(new THREE.Color('#b45309'), new THREE.Color('#f59e0b'), Math.min(1, (slope - 11.5) / 9));
      } else {
        c.setRGB(base * 0.85, base * 0.95, base * 1.12);
      }
    }

    colors[i * 3] = c.r;
    colors[i * 3 + 1] = c.g;
    colors[i * 3 + 2] = c.b;
  }

  geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  geo.computeVertexNormals();
  return geo;
}
