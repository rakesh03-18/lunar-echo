import { useMemo, useState, useEffect } from 'react';
import { Canvas, useThree } from '@react-three/fiber';
import { OrbitControls, Html } from '@react-three/drei';
import {
  buildLunarTerrainGeometry,
  DEMO_BOULDERS,
  sampleLunarHeight,
  type TerrainOverlayMode,
} from './LunarTerrainGeometry';
import { CANDIDATE_SITES, type CandidateSite } from '../../data/missionData';
import { checkWebGLSupport, useViewportFlags } from '../../utils/webgl';

interface DigitalTwinSceneProps {
  mode: TerrainOverlayMode;
  showLandingZones: boolean;
  selectedSiteId: CandidateSite['id'];
  onSelectSite: (id: CandidateSite['id']) => void;
}

function TwinTouchActionSync({ zoomEnabled }: { zoomEnabled: boolean }) {
  const { gl } = useThree();
  useEffect(() => {
    gl.domElement.style.touchAction = zoomEnabled ? 'none' : 'pan-y';
  }, [gl, zoomEnabled]);
  return null;
}

function TwinTerrainContent({
  mode,
  showLandingZones,
  selectedSiteId,
  onSelectSite,
  isMobile,
  zoomEnabled,
}: DigitalTwinSceneProps & { isMobile: boolean; zoomEnabled: boolean }) {
  const geometry = useMemo(
    () => buildLunarTerrainGeometry(16, isMobile ? 84 : 136, mode),
    [mode, isMobile]
  );

  return (
    <>
      <color attach="background" args={['#040812']} />
      <fog attach="fog" args={['#040812', 14, 28]} />

      <ambientLight intensity={mode === 'terrain' ? 0.28 : 0.65} color="#cbd5e1" />
      <directionalLight
        castShadow
        position={[9, 7, 5]}
        intensity={mode === 'terrain' ? 2.4 : 1.4}
        color="#f8fafc"
      />
      <directionalLight position={[-7, 4, -6]} intensity={0.6} color="#22d3ee" />

      <mesh geometry={geometry} receiveShadow>
        <meshStandardMaterial vertexColors roughness={0.88} metalness={0.08} />
      </mesh>

      {/* Surface boulders */}
      {DEMO_BOULDERS.map((b, idx) => {
        const y = sampleLunarHeight(b.x, b.z);
        const isHazardHighlight = mode === 'hazards';
        return (
          <mesh
            key={idx}
            castShadow
            position={[b.x, y + b.scale * 0.45, b.z]}
            rotation={[b.rot, b.rot * 1.3, 0]}
          >
            <dodecahedronGeometry args={[b.scale, 0]} />
            <meshStandardMaterial
              color={isHazardHighlight ? '#f59e0b' : '#64748b'}
              emissive={isHazardHighlight ? '#b45309' : '#000000'}
              emissiveIntensity={isHazardHighlight ? 0.65 : 0}
              roughness={0.85}
              flatShading
            />
          </mesh>
        );
      })}

      {/* Candidate Landing Sites & Footprints */}
      {showLandingZones &&
        CANDIDATE_SITES.map((site) => {
          const [sx, sz] = site.position;
          const sy = sampleLunarHeight(sx, sz);
          const isSelected = site.id === selectedSiteId;
          const color =
            site.id === 'alpha' ? '#22d3ee' : site.id === 'beta' ? '#8b5cf6' : '#f59e0b';

          return (
            <group key={site.id} position={[sx, sy + 0.03, sz]}>
              {/* Simulated Dispersion Footprint Ring */}
              <mesh rotation={[-Math.PI / 2, 0, 0]} scale={isSelected ? 1.08 : 1}>
                <ringGeometry args={[0.78, 0.84, 48]} />
                <meshBasicMaterial color={color} transparent opacity={isSelected ? 0.92 : 0.48} />
              </mesh>

              {/* Vertical Marker Stem + Beacon */}
              <mesh position={[0, 0.5, 0]}>
                <cylinderGeometry args={[0.02, 0.02, 1.0, 8]} />
                <meshBasicMaterial color={color} transparent opacity={0.75} />
              </mesh>
              <mesh
                position={[0, 1.04, 0]}
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectSite(site.id);
                }}
              >
                <octahedronGeometry args={[isSelected ? 0.18 : 0.13, 0]} />
                <meshStandardMaterial color={color} emissive={color} emissiveIntensity={1.4} />
              </mesh>

              <Html position={[0, 1.32, 0]} center distanceFactor={11}>
                <button
                  type="button"
                  onClick={() => onSelectSite(site.id)}
                  className={`cursor-pointer whitespace-nowrap rounded border px-2 py-0.5 font-mono-tech text-[10px] tracking-wider transition ${
                    isSelected
                      ? 'border-cyan-300 bg-slate-950/95 text-cyan-200 shadow-[0_0_16px_rgba(34,211,238,0.45)]'
                      : 'border-slate-700/80 bg-slate-950/80 text-slate-300 hover:border-cyan-400/60'
                  }`}
                >
                  {site.name.toUpperCase()}
                </button>
              </Html>
            </group>
          );
        })}

      <OrbitControls
        enableDamping
        dampingFactor={0.07}
        enableZoom={zoomEnabled}
        minDistance={4.5}
        maxDistance={15}
        maxPolarAngle={Math.PI / 2 - 0.14}
        minPolarAngle={0.28}
      />
      <TwinTouchActionSync zoomEnabled={zoomEnabled} />
    </>
  );
}

export function DigitalTwinScene(props: DigitalTwinSceneProps) {
  const [webglOk, setWebglOk] = useState(true);
  const [zoomEnabled, setZoomEnabled] = useState(false);
  const { isMobile } = useViewportFlags();

  useEffect(() => {
    setWebglOk(checkWebGLSupport());
  }, []);

  if (!webglOk) {
    return (
      <div className="relative h-full w-full overflow-hidden rounded-xl bg-slate-950">
        <img
          src="/assets/lunar-crater-boulder-dem.png"
          alt="Demonstration lunar terrain digital twin fallback"
          className="h-full w-full object-cover opacity-75"
        />
        <div className="absolute inset-0 flex items-center justify-center bg-slate-950/60 p-6 text-center">
          <div className="max-w-md rounded-lg border border-cyan-500/30 bg-slate-950/90 p-5">
            <p className="font-mono-tech text-xs text-cyan-400">WEBGL FALLBACK ACTIVE</p>
            <p className="mt-2 text-sm text-slate-300">
              Interactive 3D rendering is unavailable in this browser context. Displaying static demonstration terrain relief.
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div
      className="relative h-full w-full touch-pan-y"
      onMouseLeave={() => setZoomEnabled(false)}
    >
      <Canvas
        shadows
        dpr={isMobile ? [1, 1.3] : [1, 1.75]}
        camera={{ position: [5.5, 5.2, 7.2], fov: 44 }}
        gl={{ antialias: true }}
        onCreated={({ gl }) => {
          gl.domElement.style.touchAction = 'pan-y';
        }}
      >
        <TwinTerrainContent {...props} isMobile={isMobile} zoomEnabled={zoomEnabled} />
      </Canvas>
      <button
        type="button"
        onClick={() => setZoomEnabled((z) => !z)}
        className="font-mono-tech absolute top-3 right-3 z-10 cursor-pointer rounded border border-slate-700/90 bg-[#03060d]/85 px-2.5 py-1 text-[10px] tracking-wider text-cyan-200 backdrop-blur-sm transition hover:border-cyan-400"
      >
        {zoomEnabled ? 'SCROLL ZOOM: ON (CLICK TO LOCK)' : 'SCROLL ZOOM: OFF (CLICK TO ZOOM)'}
      </button>
    </div>
  );
}
