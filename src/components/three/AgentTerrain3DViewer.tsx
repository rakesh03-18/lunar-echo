import { useEffect, useMemo, useState } from 'react';
import { Canvas, type ThreeEvent } from '@react-three/fiber';
import { Html, Line, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import type { A2Output, A3TrajectoryPoint } from '../../services/agentApi';
import type { A2ReconstructionModel } from '../../services/a2Api';
import { checkWebGLSupport } from '../../utils/webgl';
import { LunarLanderMesh } from './LunarLanderMesh';

export type A2ViewLayer = 'terrain' | 'elevation' | 'slope' | 'hazards';

interface InspectedPoint {
  x_m: number;
  z_m: number;
  elevation_m: number;
  slope_deg: number;
}

interface AgentTerrain3DViewerProps {
  a2: A2Output | A2ReconstructionModel;
  layer: A2ViewLayer;
  showHazards?: boolean;
  footprint?: {
    x_m: number;
    z_m: number;
    radius_m: number;
    outcome: 'SUCCESS' | 'MARGINAL' | 'FAILURE';
  } | null;
  trajectory?: A3TrajectoryPoint[];
  playbackProgress?: number; // 0..1
  onInspectPoint?: (pt: InspectedPoint) => void;
}

interface NormalizedViewerTerrain {
  gridW: number;
  gridH: number;
  spanX: number;
  spanZ: number;
  minE: number;
  maxE: number;
  meanE: number;
  elevGrid: number[][];
  slopeGrid: number[][];
  hazards: Array<{
    id: string;
    kind: string;
    x_m: number;
    z_m: number;
    y_elevation_m: number;
    diameter_m: number;
  }>;
}

function isLegacyA2Output(val: A2Output | A2ReconstructionModel): val is A2Output {
  return 'stats' in val && 'grid_dim' in val && Array.isArray(val.elevation_grid);
}

function normalizeA2Terrain(a2: A2Output | A2ReconstructionModel): NormalizedViewerTerrain | null {
  if (isLegacyA2Output(a2)) {
    const dim = Math.max(2, a2.grid_dim || a2.elevation_grid.length || 2);
    return {
      gridW: dim,
      gridH: dim,
      spanX: a2.span_x_m || 160,
      spanZ: a2.span_z_m || 160,
      minE: a2.stats.min_elevation_m,
      maxE: a2.stats.max_elevation_m,
      meanE: a2.stats.mean_elevation_m,
      elevGrid: a2.elevation_grid,
      slopeGrid: a2.slope_grid_deg,
      hazards: a2.projected_hazards ?? [],
    };
  }

  const mesh = a2.mesh;
  const met = a2.metrics;
  if (!mesh || !met || !Array.isArray(mesh.elevation_grid) || mesh.elevation_grid.length < 2) {
    return null;
  }

  const meanE = met.mean_elevation_m ?? mesh.mean_elevation_m ?? 0;
  const spanX = mesh.span_x_m ?? met.span_x_m ?? 160;
  const spanZ = mesh.span_y_m ?? met.span_y_m ?? spanX;
  const elevGrid = mesh.elevation_grid.map((row) => row.map((v) => (v === null ? meanE : v)));
  const slopeGrid = mesh.slope_grid_deg
    ? mesh.slope_grid_deg.map((row) => row.map((v) => (v === null ? 0 : v)))
    : elevGrid.map((row) => row.map(() => 0));

  const rawHazards = a2.a1_integration?.a1_georeferenced ? (a2.a1_integration.projected_hazards ?? []) : [];
  const hazards = rawHazards.map((hz) => ({
    id: hz.id,
    kind: String(hz.kind || 'crater'),
    x_m: (hz.norm_x - 0.5) * spanX,
    z_m: (hz.norm_y - 0.5) * spanZ,
    y_elevation_m: hz.elevation_m,
    diameter_m: 4.0,
  }));

  return {
    gridW: Math.max(2, mesh.grid_w),
    gridH: Math.max(2, mesh.grid_h),
    spanX,
    spanZ,
    minE: met.min_elevation_m ?? mesh.min_elevation_m ?? meanE,
    maxE: met.max_elevation_m ?? mesh.max_elevation_m ?? meanE,
    meanE,
    elevGrid,
    slopeGrid,
    hazards,
  };
}

function buildDemBufferGeometry(terrain: NormalizedViewerTerrain, layer: A2ViewLayer): {
  geometry: THREE.BufferGeometry;
  worldScale: number;
  vertScale: number;
} {
  const { gridW, gridH, spanX, spanZ, elevGrid, slopeGrid, minE, maxE, meanE } = terrain;
  const maxSpan = Math.max(spanX, spanZ, 20);
  // Normalize 3D viewport width to 16 scene units for consistent camera framing
  const worldScale = 16.0 / maxSpan;
  const vertScale = Math.max(worldScale * 1.35, 0.14);

  const geo = new THREE.PlaneGeometry(spanX * worldScale, spanZ * worldScale, gridW - 1, gridH - 1);
  geo.rotateX(-Math.PI / 2);

  const pos = geo.attributes.position;
  const rangeE = Math.max(0.1, maxE - minE);
  const colors = new Float32Array(pos.count * 3);
  const c = new THREE.Color();

  for (let r = 0; r < gridH; r++) {
    for (let col = 0; col < gridW; col++) {
      const idx = r * gridW + col;
      const e = elevGrid[r]?.[col] ?? meanE;
      const s = slopeGrid[r]?.[col] ?? 0;
      pos.setY(idx, (e - meanE) * vertScale);

      const normH = (e - minE) / rangeE;
      if (layer === 'terrain') {
        const shade = 0.28 + normH * 0.38;
        c.setRGB(shade * 0.94, shade * 0.97, shade * 1.04);
      } else if (layer === 'elevation') {
        if (normH < 0.45) {
          c.lerpColors(new THREE.Color('#091326'), new THREE.Color('#0891b2'), normH / 0.45);
        } else if (normH < 0.8) {
          c.lerpColors(new THREE.Color('#0891b2'), new THREE.Color('#22d3ee'), (normH - 0.45) / 0.35);
        } else {
          c.lerpColors(new THREE.Color('#22d3ee'), new THREE.Color('#e2e8f0'), (normH - 0.8) / 0.2);
        }
      } else if (layer === 'slope') {
        if (s < 6) {
          c.lerpColors(new THREE.Color('#0f2438'), new THREE.Color('#06b6d4'), s / 6);
        } else if (s < 12) {
          c.lerpColors(new THREE.Color('#06b6d4'), new THREE.Color('#8b5cf6'), (s - 6) / 6);
        } else {
          c.lerpColors(new THREE.Color('#f59e0b'), new THREE.Color('#ef4444'), Math.min(1, (s - 12) / 10));
        }
      } else {
        if (s > 10) {
          c.lerpColors(new THREE.Color('#b45309'), new THREE.Color('#ef4444'), Math.min(1, (s - 10) / 10));
        } else {
          const base = 0.18 + normH * 0.18;
          c.setRGB(base * 0.85, base * 0.95, base * 1.12);
        }
      }

      colors[idx * 3] = c.r;
      colors[idx * 3 + 1] = c.g;
      colors[idx * 3 + 2] = c.b;
    }
  }

  geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  geo.computeVertexNormals();
  return { geometry: geo, worldScale, vertScale };
}

function sampleFromTerrain(terrain: NormalizedViewerTerrain, x_m: number, z_m: number): InspectedPoint {
  const col = Math.min(
    terrain.gridW - 1,
    Math.max(0, Math.round(((x_m + terrain.spanX / 2) / terrain.spanX) * (terrain.gridW - 1))),
  );
  const row = Math.min(
    terrain.gridH - 1,
    Math.max(0, Math.round(((z_m + terrain.spanZ / 2) / terrain.spanZ) * (terrain.gridH - 1))),
  );
  return {
    x_m: Number(x_m.toFixed(2)),
    z_m: Number(z_m.toFixed(2)),
    elevation_m: Number((terrain.elevGrid[row]?.[col] ?? terrain.meanE).toFixed(2)),
    slope_deg: Number((terrain.slopeGrid[row]?.[col] ?? 0).toFixed(2)),
  };
}

function TerrainSceneContent({
  terrain,
  layer,
  showHazards = true,
  footprint,
  trajectory,
  playbackProgress = 1,
  onInspectPoint,
  zoomEnabled,
}: {
  terrain: NormalizedViewerTerrain;
  layer: A2ViewLayer;
  showHazards?: boolean;
  footprint?: AgentTerrain3DViewerProps['footprint'];
  trajectory?: A3TrajectoryPoint[];
  playbackProgress?: number;
  onInspectPoint?: (pt: InspectedPoint) => void;
  zoomEnabled: boolean;
}) {
  const { geometry, worldScale, vertScale } = useMemo(() => buildDemBufferGeometry(terrain, layer), [terrain, layer]);
  const meanE = terrain.meanE;

  const toScene = (xm: number, elevM: number, zm: number): [number, number, number] => [
    xm * worldScale,
    (elevM - meanE) * vertScale,
    zm * worldScale,
  ];

  const handleTerrainClick = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation();
    const x_m = e.point.x / worldScale;
    const z_m = e.point.z / worldScale;
    onInspectPoint?.(sampleFromTerrain(terrain, x_m, z_m));
  };

  // Trajectory points in scene coordinates
  const trajPoints = useMemo(() => {
    if (!trajectory || trajectory.length < 2) return null;
    // Compress vertical flight altitude into visible 3D scale while preserving touchdown
    const maxAlt = Math.max(20, trajectory[0].altitude_agl_m);
    const altScale = 6.5 / maxAlt;
    return trajectory.map((pt) => {
      const tdElev = trajectory[trajectory.length - 1].y_world_m;
      const sceneY = (tdElev - meanE) * vertScale + pt.altitude_agl_m * altScale;
      return new THREE.Vector3(pt.x_m * worldScale, sceneY, pt.z_m * worldScale);
    });
  }, [meanE, trajectory, vertScale, worldScale]);

  const activeLanderPos = useMemo<[number, number, number] | null>(() => {
    if (!trajPoints || trajPoints.length === 0) return null;
    const idx = Math.min(trajPoints.length - 1, Math.max(0, Math.round(playbackProgress * (trajPoints.length - 1))));
    const p = trajPoints[idx];
    return [p.x, p.y + 0.35, p.z];
  }, [playbackProgress, trajPoints]);

  const fpColor =
    footprint?.outcome === 'SUCCESS'
      ? '#22d3ee'
      : footprint?.outcome === 'MARGINAL'
        ? '#f59e0b'
        : '#f43f5e';

  return (
    <>
      <color attach="background" args={['#040812']} />
      <fog attach="fog" args={['#040812', 18, 34]} />

      <ambientLight intensity={layer === 'terrain' ? 0.32 : 0.65} color="#cbd5e1" />
      <directionalLight castShadow position={[10, 9, 6]} intensity={layer === 'terrain' ? 2.2 : 1.3} color="#f8fafc" />
      <directionalLight position={[-8, 5, -6]} intensity={0.55} color="#22d3ee" />

      <mesh geometry={geometry} receiveShadow onClick={handleTerrainClick}>
        <meshStandardMaterial vertexColors roughness={0.86} metalness={0.08} />
      </mesh>

      {/* Projected A1 Hazards on 3D Surface */}
      {showHazards &&
        terrain.hazards.map((hz) => {
          const pos = toScene(hz.x_m, hz.y_elevation_m, hz.z_m);
          const isCrater = hz.kind.includes('crater');
          const rScene = Math.max(0.14, Math.min(1.4, hz.diameter_m * 0.5 * worldScale));
          return (
            <group key={hz.id} position={pos}>
              {isCrater ? (
                <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.05, 0]}>
                  <ringGeometry args={[rScene * 0.78, rScene, 24]} />
                  <meshBasicMaterial color="#ef4444" transparent opacity={0.85} side={THREE.DoubleSide} />
                </mesh>
              ) : (
                <mesh position={[0, Math.max(0.12, rScene * 0.6), 0]}>
                  <dodecahedronGeometry args={[Math.max(0.12, rScene * 0.7), 0]} />
                  <meshStandardMaterial color="#f59e0b" emissive="#b45309" emissiveIntensity={0.6} flatShading />
                </mesh>
              )}
            </group>
          );
        })}

      {/* A3 Landing Dispersion Footprint */}
      {footprint && (
        <group
          position={toScene(
            footprint.x_m,
            sampleFromTerrain(terrain, footprint.x_m, footprint.z_m).elevation_m,
            footprint.z_m
          )}
        >
          <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.08, 0]}>
            <ringGeometry
              args={[
                Math.max(0.2, footprint.radius_m * worldScale * 0.92),
                Math.max(0.26, footprint.radius_m * worldScale),
                48,
              ]}
            />
            <meshBasicMaterial color={fpColor} transparent opacity={0.95} side={THREE.DoubleSide} />
          </mesh>
          <Html position={[0, 0.55, 0]} center distanceFactor={14}>
            <span className="font-mono-tech whitespace-nowrap border border-cyan-400/60 bg-slate-950/90 px-2 py-0.5 text-[9px] text-cyan-200">
              TD ({footprint.x_m}m, {footprint.z_m}m)
            </span>
          </Html>
        </group>
      )}

      {/* A3 Trajectory & Lander Animation */}
      {trajPoints && trajPoints.length >= 2 && (
        <Line points={trajPoints} color="#38bdf8" lineWidth={2} dashed dashSize={0.28} gapSize={0.14} />
      )}
      {activeLanderPos && (
        <LunarLanderMesh
          position={activeLanderPos}
          scale={0.48}
          hoverAmplitude={0}
          thrusterActive={playbackProgress < 0.99}
        />
      )}

      <OrbitControls
        enableDamping
        dampingFactor={0.08}
        enableZoom={zoomEnabled}
        minDistance={4}
        maxDistance={22}
        maxPolarAngle={Math.PI / 2 - 0.12}
        minPolarAngle={0.2}
      />
    </>
  );
}

export function AgentTerrain3DViewer(props: AgentTerrain3DViewerProps) {
  const [webglOk, setWebglOk] = useState(true);
  const [zoomEnabled, setZoomEnabled] = useState(false);

  useEffect(() => {
    setWebglOk(checkWebGLSupport());
  }, []);

  const terrain = useMemo(() => normalizeA2Terrain(props.a2), [props.a2]);

  if (!terrain) {
    return (
      <div className="flex h-full min-h-[260px] items-center justify-center border border-amber-500/40 bg-[#03060d] p-6 text-center">
        <div>
          <p className="font-mono-tech text-xs text-amber-300">A2 ELEVATION MESH NOT LOADED</p>
          <p className="mt-1 text-xs text-slate-400">
            Reconstruct or upload a DEM grid in Agent 2 to inspect the 3D terrain &amp; descent animation here.
          </p>
        </div>
      </div>
    );
  }

  if (!webglOk) {
    return (
      <div className="flex h-full min-h-[360px] items-center justify-center border border-slate-800 bg-[#03060d] p-6 text-center">
        <div>
          <p className="font-mono-tech text-xs text-amber-300">WEBGL UNAVAILABLE</p>
          <p className="mt-1 text-xs text-slate-400">
            DEM elevation &amp; slope statistics remain computed in Python ({terrain.gridW}x{terrain.gridH} grid).
          </p>
        </div>
      </div>
    );
  }

  return (
    <div
      className="relative h-[400px] w-full overflow-hidden border border-slate-800 bg-[#03060d]"
      onMouseLeave={() => setZoomEnabled(false)}
    >
      <Canvas shadows camera={{ position: [7.5, 6.8, 9.5], fov: 44 }} gl={{ antialias: true }}>
        <TerrainSceneContent
          terrain={terrain}
          layer={props.layer}
          showHazards={props.showHazards}
          footprint={props.footprint}
          trajectory={props.trajectory}
          playbackProgress={props.playbackProgress}
          onInspectPoint={props.onInspectPoint}
          zoomEnabled={zoomEnabled}
        />
      </Canvas>
      <div className="pointer-events-none absolute top-3 left-3 border border-slate-800 bg-[#03060d]/85 px-2.5 py-1 font-mono-tech text-[10px] text-slate-300">
        {terrain.spanX}m × {terrain.spanZ}m · CLICK TERRAIN TO INSPECT
      </div>
      <button
        type="button"
        onClick={() => setZoomEnabled((z) => !z)}
        className="font-mono-tech absolute top-3 right-3 z-10 cursor-pointer border border-slate-700 bg-[#03060d]/85 px-2.5 py-1 text-[10px] text-cyan-200 hover:border-cyan-400"
      >
        {zoomEnabled ? 'SCROLL ZOOM: ON' : 'SCROLL ZOOM: OFF'}
      </button>
    </div>
  );
}
