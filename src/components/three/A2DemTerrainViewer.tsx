import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentRef,
} from 'react';
import { Canvas, useThree, type ThreeEvent } from '@react-three/fiber';
import { Html, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import {
  Expand,
  Grid3x3,
  Layers,
  MapPin,
  Minimize2,
  RotateCcw,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import type {
  A2CandidateSite,
  A2ProjectedHazard,
  A2ReconstructionModel,
} from '../../services/a2Api';
import { checkWebGLSupport } from '../../utils/webgl';

export type A2ColorMode = 'elevation' | 'slope' | 'terrain' | 'texture';

export interface A2InspectedCell {
  row: number;
  col: number;
  elevation: number | null;
  slopeDeg: number | null;
  roughness: number | null;
}

interface A2DemTerrainViewerProps {
  model: A2ReconstructionModel;
  colorMode: A2ColorMode;
  onChangeColorMode: (mode: A2ColorMode) => void;
  showHazards: boolean;
  onToggleHazards: () => void;
  showCandidates: boolean;
  onToggleCandidates: () => void;
  selectedHazardId?: string | null;
  onSelectHazard?: (hz: A2ProjectedHazard | null) => void;
  onInspectCell?: (cell: A2InspectedCell) => void;
}

/**
 * Blue (low) -> Cyan/Green (intermediate) -> Yellow/Orange (high) -> Red (highest)
 * Matching Parts 3 & 4 specifications.
 */
function sampleScientificRamp(t: number, out: THREE.Color): void {
  const n = Math.min(1, Math.max(0, t));
  const c0 = new THREE.Color('#1d4ed8'); // Blue
  const c1 = new THREE.Color('#06b6d4'); // Cyan
  const c2 = new THREE.Color('#22c55e'); // Green
  const c3 = new THREE.Color('#f97316'); // Yellow/Orange
  const c4 = new THREE.Color('#ef4444'); // Red

  if (n < 0.30) {
    out.lerpColors(c0, c1, n / 0.30);
  } else if (n < 0.58) {
    out.lerpColors(c1, c2, (n - 0.30) / 0.28);
  } else if (n < 0.80) {
    out.lerpColors(c2, c3, (n - 0.58) / 0.22);
  } else {
    out.lerpColors(c3, c4, (n - 0.80) / 0.20);
  }
}

function buildRealDemMesh(
  model: A2ReconstructionModel,
  colorMode: A2ColorMode,
  verticalExaggeration: number,
): {
  geometry: THREE.BufferGeometry;
  sceneW: number;
  sceneD: number;
  vertScale: number;
  meanElev: number;
} {
  const mesh = model.mesh;
  if (!mesh) {
    return {
      geometry: new THREE.BufferGeometry(),
      sceneW: 10,
      sceneD: 10,
      vertScale: 1,
      meanElev: 0,
    };
  }

  const gw = mesh.grid_w;
  const gh = mesh.grid_h;
  const aspect = gw / Math.max(1, gh);
  const sceneW = aspect >= 1 ? 15.0 : 15.0 * aspect;
  const sceneD = aspect >= 1 ? 15.0 / aspect : 15.0;

  const rangeE = Math.max(1e-4, model.metrics.elevation_range_m);
  const minE = model.metrics.min_elevation_m;
  const meanE = model.metrics.mean_elevation_m;
  const spanMeters = model.metrics.span_x_m ?? 100.0;
  // Physical true ratio scaled to viewport + user vertical exaggeration
  const baseVertScale = model.metrics.scale_known
    ? Math.max(sceneW / Math.max(1, spanMeters), 2.4 / rangeE)
    : 2.6 / rangeE;
  const vertScale = baseVertScale * verticalExaggeration;

  const numVerts = gw * gh;
  const positions = new Float32Array(numVerts * 3);
  const colors = new Float32Array(numVerts * 3);
  const uvs = new Float32Array(numVerts * 2);
  const color = new THREE.Color();

  const maxSlope = Math.max(1.0, model.metrics.max_slope_deg ?? 25.0);
  const minSlope = model.metrics.min_slope_deg ?? 0.0;
  const slopeSpan = Math.max(0.5, maxSlope - minSlope);

  const invMat = mesh.dem_to_img_inverse;
  const fullW = Math.max(1, (mesh.raster_width ?? gw) - 1);
  const fullH = Math.max(1, (mesh.raster_height ?? gh) - 1);
  const imgW = Math.max(1, mesh.source_image_width ?? model.source?.image_width ?? 1);
  const imgH = Math.max(1, mesh.source_image_height ?? model.source?.image_height ?? 1);

  for (let r = 0; r < gh; r++) {
    const nz = r / Math.max(1, gh - 1) - 0.5;
    const demRow = (r / Math.max(1, gh - 1)) * fullH;
    for (let c = 0; c < gw; c++) {
      const nx = c / Math.max(1, gw - 1) - 0.5;
      const demCol = (c / Math.max(1, gw - 1)) * fullW;
      const idx = r * gw + c;
      const isValid = mesh.valid_grid[r]?.[c] ?? false;
      const rawE = mesh.elevation_grid[r]?.[c];
      const e = isValid && rawE !== null ? rawE : meanE;
      const sRaw = mesh.slope_grid_deg?.[r]?.[c] ?? null;

      positions[idx * 3] = nx * sceneW;
      positions[idx * 3 + 1] = (e - meanE) * vertScale;
      positions[idx * 3 + 2] = nz * sceneD;

      // Aligned image UV coordinates when registration inverse affine transform exists
      if (invMat && invMat.length >= 2) {
        const ix = invMat[0][0] * demCol + invMat[0][1] * demRow + invMat[0][2];
        const iy = invMat[1][0] * demCol + invMat[1][1] * demRow + invMat[1][2];
        uvs[idx * 2] = Math.min(1, Math.max(0, ix / imgW));
        uvs[idx * 2 + 1] = Math.min(1, Math.max(0, 1.0 - iy / imgH));
      } else {
        uvs[idx * 2] = c / Math.max(1, gw - 1);
        uvs[idx * 2 + 1] = 1.0 - r / Math.max(1, gh - 1);
      }

      if (!isValid) {
        color.set('#090e1a');
      } else if (colorMode === 'texture') {
        color.setRGB(1, 1, 1);
      } else if (colorMode === 'slope' && sRaw !== null) {
        sampleScientificRamp((sRaw - minSlope) / slopeSpan, color);
      } else if (colorMode === 'terrain') {
        const normH = (e - minE) / rangeE;
        const shade = 0.25 + normH * 0.45;
        color.setRGB(shade * 0.92, shade * 0.97, shade * 1.06);
      } else {
        const normH = (e - minE) / rangeE;
        sampleScientificRamp(normH, color);
      }

      colors[idx * 3] = color.r;
      colors[idx * 3 + 1] = color.g;
      colors[idx * 3 + 2] = color.b;
    }
  }

  // Generate triangle indices ONLY for quads where all triangle vertices are valid (real NoData handling!)
  const indices: number[] = [];
  for (let r = 0; r < gh - 1; r++) {
    for (let c = 0; c < gw - 1; c++) {
      const v00 = r * gw + c;
      const v10 = r * gw + (c + 1);
      const v01 = (r + 1) * gw + c;
      const v11 = (r + 1) * gw + (c + 1);

      const ok00 = mesh.valid_grid[r]?.[c] ?? false;
      const ok10 = mesh.valid_grid[r]?.[c + 1] ?? false;
      const ok01 = mesh.valid_grid[r + 1]?.[c] ?? false;
      const ok11 = mesh.valid_grid[r + 1]?.[c + 1] ?? false;

      if (ok00 && ok01 && ok10) {
        indices.push(v00, v01, v10);
      }
      if (ok10 && ok01 && ok11) {
        indices.push(v10, v01, v11);
      }
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geo.setAttribute('color', new THREE.BufferAttribute(colors, 3));
  geo.setAttribute('uv', new THREE.BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  geo.computeVertexNormals();

  return { geometry: geo, sceneW, sceneD, vertScale, meanElev: meanE };
}

function CameraController({
  viewMode,
  zoomDeltaSignal,
  resetSignal,
  controlsRef,
}: {
  viewMode: '3d' | '2d' | 'side';
  zoomDeltaSignal: { seq: number; factor: number };
  resetSignal: number;
  controlsRef: React.RefObject<ComponentRef<typeof OrbitControls> | null>;
}) {
  const { camera } = useThree();

  useEffect(() => {
    if (viewMode === '2d') {
      camera.position.set(0, 18.5, 0.01);
    } else if (viewMode === 'side') {
      camera.position.set(17.5, 2.8, 0.01);
    } else {
      camera.position.set(11.5, 9.2, 12.2);
    }
    camera.lookAt(0, 0, 0);
    controlsRef.current?.target.set(0, 0, 0);
    controlsRef.current?.update();
  }, [camera, controlsRef, resetSignal, viewMode]);

  useEffect(() => {
    if (zoomDeltaSignal.seq === 0) return;
    const ctrl = controlsRef.current;
    const target = ctrl ? ctrl.target : new THREE.Vector3(0, 0, 0);
    const offset = camera.position.clone().sub(target);
    const nextLen = Math.min(28, Math.max(4, offset.length() * zoomDeltaSignal.factor));
    offset.setLength(nextLen);
    camera.position.copy(target).add(offset);
    ctrl?.update();
  }, [camera, controlsRef, zoomDeltaSignal]);

  return null;
}

function DemScene({
  model,
  colorMode,
  wireframe,
  verticalExaggeration,
  viewMode,
  showHazards,
  showCandidates,
  selectedHazardId,
  onSelectHazard,
  zoomDeltaSignal,
  resetSignal,
  onInspectCell,
}: {
  model: A2ReconstructionModel;
  colorMode: A2ColorMode;
  wireframe: boolean;
  verticalExaggeration: number;
  viewMode: '3d' | '2d' | 'side';
  showHazards: boolean;
  showCandidates: boolean;
  selectedHazardId?: string | null;
  onSelectHazard?: (hz: A2ProjectedHazard | null) => void;
  zoomDeltaSignal: { seq: number; factor: number };
  resetSignal: number;
  onInspectCell?: (cell: A2InspectedCell) => void;
}) {
  const controlsRef = useRef<ComponentRef<typeof OrbitControls>>(null);
  const { geometry, sceneW, sceneD, vertScale, meanElev } = useMemo(
    () => buildRealDemMesh(model, colorMode, verticalExaggeration),
    [colorMode, model, verticalExaggeration],
  );

  const textureAligned = Boolean(model.model?.texture_aligned ?? model.a1_integration.texture_aligned);
  const textureUrl = textureAligned && colorMode === 'texture' ? model.source?.image_url ?? null : null;
  const [loadedTexture, setLoadedTexture] = useState<{ url: string; tex: THREE.Texture } | null>(null);

  useEffect(() => {
    if (!textureUrl) return;
    let active = true;
    const loader = new THREE.TextureLoader();
    loader.load(textureUrl, (tex) => {
      if (!active) {
        tex.dispose();
        return;
      }
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.needsUpdate = true;
      setLoadedTexture((prev) => {
        if (prev && prev.tex !== tex) prev.tex.dispose();
        return { url: textureUrl, tex };
      });
    });
    return () => {
      active = false;
    };
  }, [textureUrl]);

  const activeTexture = textureUrl && loadedTexture?.url === textureUrl ? loadedTexture.tex : null;

  useEffect(() => {
    return () => {
      geometry.dispose();
    };
  }, [geometry]);

  const toScenePos = (normX: number, normY: number, elevM: number): [number, number, number] => [
    (normX - 0.5) * sceneW,
    (elevM - meanElev) * vertScale + 0.14,
    (normY - 0.5) * sceneD,
  ];

  const handleClick = (e: ThreeEvent<MouseEvent>) => {
    e.stopPropagation();
    if (!model.mesh) return;
    const gw = model.mesh.grid_w;
    const gh = model.mesh.grid_h;
    const nx = e.point.x / sceneW + 0.5;
    const nz = e.point.z / sceneD + 0.5;
    const col = Math.min(gw - 1, Math.max(0, Math.round(nx * (gw - 1))));
    const row = Math.min(gh - 1, Math.max(0, Math.round(nz * (gh - 1))));
    onInspectCell?.({
      row,
      col,
      elevation: model.mesh.elevation_grid[row]?.[col] ?? null,
      slopeDeg: model.mesh.slope_grid_deg?.[row]?.[col] ?? null,
      roughness: model.mesh.roughness_grid_m?.[row]?.[col] ?? null,
    });
  };

  const aligned = model.a1_integration.a1_georeferenced;
  const hazards: A2ProjectedHazard[] = aligned && showHazards ? model.a1_integration.projected_hazards : [];
  const candidates: A2CandidateSite[] = aligned && showCandidates ? model.a1_integration.candidate_sites : [];

  return (
    <>
      <color attach="background" args={['#040814']} />
      <fog attach="fog" args={['#040814', 22, 42]} />

      <ambientLight intensity={0.48} color="#cbd5e1" />
      <directionalLight position={[12, 14, 8]} intensity={1.75} color="#f8fafc" />
      <directionalLight position={[-10, 6, -8]} intensity={0.55} color="#22d3ee" />

      <mesh geometry={geometry} onClick={handleClick}>
        <meshStandardMaterial
          map={activeTexture}
          vertexColors={!activeTexture}
          wireframe={wireframe}
          roughness={0.85}
          metalness={0.08}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* Coordinate Axes when spatial data loaded */}
      <axesHelper args={[3.2]} position={[-sceneW * 0.5, -1.2, -sceneD * 0.5]} />

      {/* Registered A1 Hazards ONLY when spatial alignment verified */}
      {hazards.map((hz) => {
        const hzColor =
          hz.color_hex ??
          (hz.kind.includes('crater')
            ? '#ef4444'
            : hz.kind.includes('boulder')
              ? '#f97316'
              : hz.kind.includes('rock')
                ? '#eab308'
                : '#a855f7');
        const isSel = selectedHazardId === hz.id;
        return (
          <group
            key={hz.id}
            position={toScenePos(hz.norm_x, hz.norm_y, hz.elevation_m)}
            onClick={(ev) => {
              ev.stopPropagation();
              onSelectHazard?.(isSel ? null : hz);
            }}
          >
            <mesh>
              <sphereGeometry args={[isSel ? 0.28 : 0.18, 12, 12]} />
              <meshStandardMaterial
                color={hzColor}
                emissive={isSel ? '#22d3ee' : hzColor}
                emissiveIntensity={isSel ? 1.2 : 0.5}
              />
            </mesh>
            {isSel && (
              <Html position={[0, 0.48, 0]} center distanceFactor={14}>
                <span className="font-mono-tech whitespace-nowrap rounded border border-cyan-400 bg-[#040916]/95 px-1.5 py-0.5 text-[9px] font-bold text-cyan-100">
                  {hz.id} · {hz.label} ({hz.elevation_m} {model.metrics.units})
                </span>
              </Html>
            )}
          </group>
        );
      })}

      {/* Registered Candidate Landing Sites ONLY when aligned */}
      {candidates.map((cand) => {
        const markerHex =
          cand.marker_color === 'red'
            ? '#ef4444'
            : cand.marker_color === 'yellow'
              ? '#eab308'
              : '#22c55e';
        const label = cand.display_name ?? cand.candidate_id;
        return (
          <group key={cand.candidate_id} position={toScenePos(cand.norm_x, cand.norm_y, cand.elevation_m)}>
            <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.06, 0]}>
              <ringGeometry args={[0.35, 0.52, 32]} />
              <meshBasicMaterial color={markerHex} side={THREE.DoubleSide} />
            </mesh>
            <Html position={[0, 0.5, 0]} center distanceFactor={14}>
              <span
                className="font-mono-tech whitespace-nowrap rounded border px-2 py-0.5 text-[9px] font-bold text-white"
                style={{ backgroundColor: '#050b16ee', borderColor: markerHex }}
              >
                {label}
              </span>
            </Html>
          </group>
        );
      })}

      <OrbitControls
        ref={controlsRef}
        enableRotate
        enablePan
        enableZoom
        enableDamping
        dampingFactor={0.08}
        minDistance={3.5}
        maxDistance={28}
        maxPolarAngle={Math.PI / 2 - 0.05}
      />
      <CameraController
        viewMode={viewMode}
        zoomDeltaSignal={zoomDeltaSignal}
        resetSignal={resetSignal}
        controlsRef={controlsRef}
      />
    </>
  );
}

export function A2DemTerrainViewer({
  model,
  colorMode,
  onChangeColorMode,
  showHazards,
  onToggleHazards,
  showCandidates,
  onToggleCandidates,
  selectedHazardId,
  onSelectHazard,
  onInspectCell,
}: A2DemTerrainViewerProps) {
  const [webglOk, setWebglOk] = useState(true);
  const [viewMode, setViewMode] = useState<'3d' | '2d' | 'side'>('3d');
  const [wireframe, setWireframe] = useState(false);
  const [verticalExag, setVerticalExag] = useState(1.5);
  const [zoomSignal, setZoomSignal] = useState({ seq: 0, factor: 1 });
  const [resetSeq, setResetSeq] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(false);

  const containerRef = useRef<HTMLDivElement>(null);
  const textureAligned = Boolean(model.model?.texture_aligned ?? model.a1_integration.texture_aligned);

  useEffect(() => {
    setWebglOk(checkWebGLSupport());
  }, []);

  useEffect(() => {
    const onFs = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', onFs);
    return () => document.removeEventListener('fullscreenchange', onFs);
  }, []);

  const toggleFullscreen = () => {
    if (!containerRef.current) return;
    if (!document.fullscreenElement) {
      void containerRef.current.requestFullscreen().catch(() => {});
    } else {
      void document.exitFullscreen().catch(() => {});
    }
  };

  return (
    <div
      ref={containerRef}
      className="flex flex-col rounded-xl border border-cyan-500/35 bg-[#060d1e]/95 p-3.5 shadow-[0_0_24px_rgba(34,211,238,0.08)]"
    >
      {/* Viewer Top Control Bar */}
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5 font-mono-tech text-[10px]">
          {(
            [
              ['3d', '3D Perspective'],
              ['2d', 'Top View'],
              ['side', 'Side View'],
            ] as const
          ).map(([vm, lbl]) => (
            <button
              key={vm}
              type="button"
              onClick={() => setViewMode(vm)}
              className={`cursor-pointer rounded border px-2 py-1 transition ${
                viewMode === vm
                  ? 'border-cyan-400/70 bg-cyan-500/20 text-cyan-100'
                  : 'border-slate-700 bg-[#040914] text-slate-400 hover:text-white'
              }`}
            >
              {lbl}
            </button>
          ))}

          <button
            type="button"
            onClick={() => setWireframe((w) => !w)}
            className={`inline-flex cursor-pointer items-center gap-1 rounded border px-2 py-1 transition ${
              wireframe
                ? 'border-cyan-400/70 bg-cyan-500/20 text-cyan-100'
                : 'border-slate-700 bg-[#040914] text-slate-300'
            }`}
          >
            <Grid3x3 className="h-3 w-3" />
            Wireframe
          </button>

          {(['elevation', 'slope', 'terrain', 'texture'] as A2ColorMode[]).map((cm) => (
            <button
              key={cm}
              type="button"
              disabled={(cm === 'slope' && !model.metrics.calculable) || (cm === 'texture' && !textureAligned)}
              title={
                cm === 'texture' && !textureAligned
                  ? 'Texture alignment unavailable until image and DEM are spatially registered'
                  : undefined
              }
              onClick={() => onChangeColorMode(cm)}
              className={`inline-flex cursor-pointer items-center gap-1 rounded border px-2 py-1 capitalize transition disabled:opacity-40 ${
                colorMode === cm
                  ? 'border-cyan-400/70 bg-cyan-500/20 text-white'
                  : 'border-slate-700 bg-[#040914] text-slate-400 hover:text-white'
              }`}
            >
              <Layers className="h-3 w-3" />
              {cm === 'texture' ? 'Image Texture' : cm}
            </button>
          ))}

          <button
            type="button"
            disabled={!model.a1_integration.a1_georeferenced}
            onClick={onToggleHazards}
            title={
              model.a1_integration.a1_georeferenced
                ? 'Toggle georeferenced A1 hazards'
                : 'Disabled: A1 hazard coordinates are not georeferenced to this DEM'
            }
            className={`cursor-pointer rounded border px-2 py-1 transition disabled:opacity-40 ${
              showHazards && model.a1_integration.a1_georeferenced
                ? 'border-amber-400/70 bg-amber-500/15 text-amber-200'
                : 'border-slate-700 bg-[#040914] text-slate-400'
            }`}
          >
            Hazards ({model.a1_integration.projected_hazards.length})
          </button>

          <button
            type="button"
            disabled={!model.a1_integration.a1_georeferenced}
            onClick={onToggleCandidates}
            title={
              model.a1_integration.a1_georeferenced
                ? 'Toggle mapped candidate sites'
                : 'Disabled: A1 candidate coordinates are not georeferenced to this DEM'
            }
            className={`inline-flex cursor-pointer items-center gap-1 rounded border px-2 py-1 transition disabled:opacity-40 ${
              showCandidates && model.a1_integration.a1_georeferenced
                ? 'border-emerald-400/70 bg-emerald-500/15 text-emerald-200'
                : 'border-slate-700 bg-[#040914] text-slate-400'
            }`}
          >
            <MapPin className="h-3 w-3" />
            Sites ({model.a1_integration.candidate_sites.length})
          </button>
        </div>

        {/* Vertical Exaggeration Slider */}
        <div className="flex items-center gap-2 font-mono-tech text-[10px]">
          <span className="text-slate-400">Vert. Exag:</span>
          <input
            type="range"
            min={1}
            max={4}
            step={0.25}
            value={verticalExag}
            onChange={(e) => setVerticalExag(Number(e.target.value))}
            className="w-20 accent-cyan-400"
          />
          <span
            className={`rounded border px-1.5 py-0.5 ${
              verticalExag > 1
                ? 'border-amber-400/50 bg-amber-500/15 text-amber-200'
                : 'border-slate-700 bg-[#040914] text-cyan-200'
            }`}
          >
            {verticalExag.toFixed(2)}× {verticalExag > 1 ? '(Exaggerated)' : '(1:1)'}
          </span>
        </div>
      </div>

      {/* Three.js Canvas */}
      <div className="relative h-[430px] w-full overflow-hidden rounded-lg border border-slate-800 bg-[#03060d]">
        {!webglOk ? (
          <div className="flex h-full items-center justify-center p-6 text-center">
            <div>
              <p className="font-mono-tech text-xs text-amber-300">WEBGL UNAVAILABLE</p>
              <p className="mt-1 text-xs text-slate-400">
                Real DEM raster elevation &amp; slope metrics remain computed ({model.metrics.raster_width}×{model.metrics.raster_height}).
              </p>
            </div>
          </div>
        ) : (
          <Canvas shadows camera={{ position: [11.5, 9.2, 12.2], fov: 44 }} dpr={[1, 2]}>
            <DemScene
              model={model}
              colorMode={colorMode}
              wireframe={wireframe}
              verticalExaggeration={verticalExag}
              viewMode={viewMode}
              showHazards={showHazards}
              showCandidates={showCandidates}
              selectedHazardId={selectedHazardId}
              onSelectHazard={onSelectHazard}
              zoomDeltaSignal={zoomSignal}
              resetSignal={resetSeq}
              onInspectCell={onInspectCell}
            />
          </Canvas>
        )}

        {/* Top-left DEM Source & Scale Readout */}
        <div className="pointer-events-none absolute top-3 left-3 space-y-1 font-mono-tech text-[10px]">
          <div className="rounded border border-cyan-500/35 bg-[#040814]/90 px-2.5 py-1 text-cyan-200">
            DEM: {model.dem.filename} ({model.metrics.raster_width}×{model.metrics.raster_height} px)
          </div>
          <div className="rounded border border-slate-700/80 bg-[#040814]/90 px-2.5 py-1 text-slate-300">
            {model.metrics.scale_known && model.metrics.dx_m
              ? `Scale: ${model.metrics.dx_m} ${model.metrics.units}/px · ${model.metrics.span_x_m}×${model.metrics.span_y_m} ${model.metrics.units}`
              : 'Horizontal Scale: Unknown (No metric axes)'}
          </div>
        </div>

        {/* Bottom-right Zoom/Reset/Fullscreen Controls */}
        <div className="absolute right-3 bottom-3 flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setZoomSignal((s) => ({ seq: s.seq + 1, factor: 0.8 }))}
            title="Zoom in"
            className="cursor-pointer rounded border border-slate-700 bg-[#040914]/90 p-1.5 text-slate-200 hover:border-cyan-400"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setZoomSignal((s) => ({ seq: s.seq + 1, factor: 1.25 }))}
            title="Zoom out"
            className="cursor-pointer rounded border border-slate-700 bg-[#040914]/90 p-1.5 text-slate-200 hover:border-cyan-400"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => {
              setViewMode('3d');
              setResetSeq((n) => n + 1);
            }}
            title="Reset camera"
            className="inline-flex cursor-pointer items-center gap-1 rounded border border-slate-700 bg-[#040914]/90 px-2 py-1 font-mono-tech text-[10px] text-slate-200 hover:border-cyan-400"
          >
            <RotateCcw className="h-3 w-3" />
            Reset
          </button>
          <button
            type="button"
            onClick={toggleFullscreen}
            title="Fullscreen"
            className="cursor-pointer rounded border border-slate-700 bg-[#040914]/90 p-1.5 text-slate-200 hover:border-cyan-400"
          >
            {isFullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Expand className="h-3.5 w-3.5" />}
          </button>
        </div>
      </div>

      {/* Bottom Mouse Hint + Color Ramp Legend */}
      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 font-mono-tech text-[10px] text-slate-400">
        <span>
          Left-drag: Rotate · Right-drag: Pan · Scroll: Zoom · Click mesh: Inspect elevation &amp; slope
        </span>
        <div className="flex items-center gap-2">
          <span>
            {colorMode === 'slope'
              ? `${model.metrics.min_slope_deg ?? 0}°`
              : `${model.metrics.min_elevation_m} ${model.metrics.units}`}
          </span>
          <span
            className="h-2.5 w-28 rounded-sm border border-slate-700"
            style={{
              background:
                'linear-gradient(90deg, #1d4ed8 0%, #06b6d4 30%, #22c55e 58%, #f97316 80%, #ef4444 100%)',
            }}
          />
          <span>
            {colorMode === 'slope'
              ? `${model.metrics.max_slope_deg ?? 0}°`
              : `${model.metrics.max_elevation_m} ${model.metrics.units}`}
          </span>
        </div>
      </div>
    </div>
  );
}
