import { useMemo, useRef, useState, useEffect } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { OrbitControls, Stars } from '@react-three/drei';
import * as THREE from 'three';
import { LunarLanderMesh } from './LunarLanderMesh';
import {
  buildLunarTerrainGeometry,
  DEMO_BOULDERS,
  sampleLunarHeight,
} from './LunarTerrainGeometry';
import { checkWebGLSupport, usePrefersReducedMotion, useViewportFlags } from '../../utils/webgl';

function DistantEarth() {
  const earthTexture = useMemo(() => {
    const canvas = document.createElement('canvas');
    canvas.width = 256;
    canvas.height = 128;
    const ctx = canvas.getContext('2d');
    if (ctx) {
      const grad = ctx.createLinearGradient(0, 0, 256, 128);
      grad.addColorStop(0, '#0c4a6e');
      grad.addColorStop(0.45, '#1d4ed8');
      grad.addColorStop(0.75, '#0369a1');
      grad.addColorStop(1, '#082f49');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, 256, 128);
      // Continents & cloud wisps
      ctx.fillStyle = 'rgba(226, 232, 240, 0.52)';
      for (let i = 0; i < 42; i++) {
        const x = (Math.sin(i * 19.3) * 0.5 + 0.5) * 256;
        const y = (Math.cos(i * 11.7) * 0.5 + 0.5) * 110 + 9;
        const rx = 12 + (i % 5) * 8;
        const ry = 4 + (i % 3) * 3;
        ctx.beginPath();
        ctx.ellipse(x, y, rx, ry, (i % 4) * 0.3, 0, Math.PI * 2);
        ctx.fill();
      }
    }
    const tex = new THREE.CanvasTexture(canvas);
    tex.needsUpdate = true;
    return tex;
  }, []);

  return (
    <group position={[14, 6.2, -24]}>
      <mesh>
        <sphereGeometry args={[1.65, 36, 36]} />
        <meshStandardMaterial
          map={earthTexture}
          roughness={0.65}
          metalness={0.05}
          emissive="#0c4a6e"
          emissiveIntensity={0.25}
        />
      </mesh>
      {/* Subtle atmospheric scattering halo */}
      <mesh scale={1.12}>
        <sphereGeometry args={[1.65, 32, 32]} />
        <meshBasicMaterial
          color="#38bdf8"
          transparent
          opacity={0.14}
          side={THREE.BackSide}
          depthWrite={false}
        />
      </mesh>
    </group>
  );
}

function LunarDustField({ count, reducedMotion }: { count: number; reducedMotion: boolean }) {
  const pointsRef = useRef<THREE.Points>(null);

  const positions = useMemo(() => {
    const arr = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      arr[i * 3] = (Math.sin(i * 43.1) * 0.5 + (Math.random() - 0.5) * 0.5) * 14;
      arr[i * 3 + 1] = Math.random() * 2.2 - 0.1;
      arr[i * 3 + 2] = (Math.cos(i * 29.7) * 0.5 + (Math.random() - 0.5) * 0.5) * 14;
    }
    return arr;
  }, [count]);

  useFrame(({ clock }) => {
    if (!pointsRef.current || reducedMotion) return;
    pointsRef.current.rotation.y = clock.getElapsedTime() * 0.015;
  });

  return (
    <points ref={pointsRef}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <pointsMaterial
        color="#bae6fd"
        size={0.035}
        transparent
        opacity={0.42}
        sizeAttenuation
        depthWrite={false}
      />
    </points>
  );
}

function LandingZoneScanner({
  position,
  reducedMotion,
}: {
  position: [number, number, number];
  reducedMotion: boolean;
}) {
  const outerRingRef = useRef<THREE.Mesh>(null);
  const scanDiskRef = useRef<THREE.Mesh>(null);

  useFrame(({ clock }) => {
    if (reducedMotion) return;
    const t = clock.getElapsedTime();
    if (outerRingRef.current) {
      const s = 1 + Math.sin(t * 2.0) * 0.06;
      outerRingRef.current.scale.set(s, s, 1);
      outerRingRef.current.rotation.z = t * 0.25;
    }
    if (scanDiskRef.current) {
      scanDiskRef.current.position.y = position[1] + 0.04 + ((t * 0.55) % 1.35);
      const mat = scanDiskRef.current.material as THREE.MeshBasicMaterial;
      mat.opacity = 0.28 * (1 - ((t * 0.55) % 1.35) / 1.35);
    }
  });

  return (
    <group>
      {/* Target landing circle */}
      <mesh position={[position[0], position[1] + 0.02, position[2]]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[0.72, 0.78, 48]} />
        <meshBasicMaterial color="#22d3ee" transparent opacity={0.8} side={THREE.DoubleSide} />
      </mesh>
      {/* Outer dashed-feel scanning ring */}
      <mesh
        ref={outerRingRef}
        position={[position[0], position[1] + 0.025, position[2]]}
        rotation={[-Math.PI / 2, 0, 0]}
      >
        <ringGeometry args={[1.18, 1.23, 32]} />
        <meshBasicMaterial color="#38bdf8" transparent opacity={0.48} side={THREE.DoubleSide} />
      </mesh>
      {/* Vertical volumetric scan sweep */}
      <mesh
        ref={scanDiskRef}
        position={[position[0], position[1] + 0.25, position[2]]}
        rotation={[-Math.PI / 2, 0, 0]}
      >
        <ringGeometry args={[0.35, 1.15, 36]} />
        <meshBasicMaterial color="#22d3ee" transparent opacity={0.22} side={THREE.DoubleSide} depthWrite={false} />
      </mesh>
    </group>
  );
}

function CameraParallaxRig({
  pointerOffset,
  reducedMotion,
}: {
  pointerOffset: React.MutableRefObject<{ x: number; y: number }>;
  reducedMotion: boolean;
}) {
  const { camera } = useThree();
  const baseAngle = useRef(0.68);

  useFrame((_, delta) => {
    if (reducedMotion) return;
    baseAngle.current += delta * 0.045;
    const radius = 6.2;
    const targetX = Math.sin(baseAngle.current) * radius + pointerOffset.current.x * 0.55;
    const targetZ = Math.cos(baseAngle.current) * radius;
    const targetY = 2.45 + pointerOffset.current.y * 0.35;
    camera.position.x = THREE.MathUtils.lerp(camera.position.x, targetX, 0.03);
    camera.position.y = THREE.MathUtils.lerp(camera.position.y, targetY, 0.03);
    camera.position.z = THREE.MathUtils.lerp(camera.position.z, targetZ, 0.03);
    camera.lookAt(-0.3, 0.65, 0.1);
  });

  return null;
}

function PreserveVerticalTouchScroll() {
  const { gl } = useThree();
  useEffect(() => {
    gl.domElement.style.touchAction = 'pan-y';
  }, [gl]);
  return null;
}

function HeroSceneContent({
  isMobile,
  reducedMotion,
  pointerOffset,
  userInteracting,
}: {
  isMobile: boolean;
  reducedMotion: boolean;
  pointerOffset: React.MutableRefObject<{ x: number; y: number }>;
  userInteracting: boolean;
}) {
  const terrainGeo = useMemo(
    () => buildLunarTerrainGeometry(24, isMobile ? 84 : 156, 'terrain'),
    [isMobile]
  );

  const siteAlphaY = useMemo(() => sampleLunarHeight(-0.3, 0.1), []);

  return (
    <>
      <color attach="background" args={['#03060d']} />
      <fog attach="fog" args={['#03060d', 11, 28]} />

      {/* Low-angle cinematic lunar sunlight + cool space rim lighting */}
      <ambientLight intensity={0.22} color="#94a3b8" />
      <directionalLight
        castShadow
        position={[11, 5.5, 6]}
        intensity={2.75}
        color="#f8fafc"
        shadow-mapSize-width={isMobile ? 1024 : 2048}
        shadow-mapSize-height={isMobile ? 1024 : 2048}
        shadow-camera-near={1}
        shadow-camera-far={30}
        shadow-camera-left={-9}
        shadow-camera-right={9}
        shadow-camera-top={9}
        shadow-camera-bottom={-9}
      />
      <directionalLight position={[-8, 3, -7]} intensity={0.75} color="#38bdf8" />
      <pointLight position={[-0.3, siteAlphaY + 0.55, 0.1]} intensity={1.1} distance={4.5} color="#22d3ee" />

      <Stars radius={45} depth={30} count={isMobile ? 900 : 2200} factor={2.8} saturation={0.15} fade speed={0.4} />
      <DistantEarth />

      {/* Cratered Lunar Surface */}
      <mesh geometry={terrainGeo} receiveShadow>
        <meshStandardMaterial vertexColors roughness={0.93} metalness={0.04} />
      </mesh>

      {/* Scattered Lunar Boulders */}
      {DEMO_BOULDERS.map((b, idx) => {
        const y = sampleLunarHeight(b.x, b.z);
        return (
          <mesh
            key={idx}
            castShadow
            receiveShadow
            position={[b.x, y + b.scale * 0.4, b.z]}
            rotation={[b.rot, b.rot * 1.4, 0]}
          >
            <dodecahedronGeometry args={[b.scale, 0]} />
            <meshStandardMaterial color="#64748b" roughness={0.92} metalness={0.05} flatShading />
          </mesh>
        );
      })}

      {/* Primary Focus: Hovering Lunar Lander */}
      <LunarLanderMesh
        position={[-0.3, siteAlphaY + 1.52, 0.1]}
        scale={1.08}
        thrusterActive
        reducedMotion={reducedMotion}
      />

      {/* Highlighted Landing Zone & Scanner */}
      <LandingZoneScanner position={[-0.3, siteAlphaY, 0.1]} reducedMotion={reducedMotion} />

      {/* Floating Regolith Dust Particles */}
      <LunarDustField count={isMobile ? 90 : 220} reducedMotion={reducedMotion} />

      {!userInteracting && (
        <CameraParallaxRig pointerOffset={pointerOffset} reducedMotion={reducedMotion} />
      )}

      {!isMobile && (
        <OrbitControls
          enablePan={false}
          enableZoom={false}
          minDistance={3.8}
          maxDistance={10.5}
          minPolarAngle={0.45}
          maxPolarAngle={Math.PI / 2 - 0.12}
          target={[-0.3, 0.65, 0.1]}
        />
      )}
      <PreserveVerticalTouchScroll />
    </>
  );
}

export function HeroLunarScene() {
  const [webglOk, setWebglOk] = useState(true);
  const [userInteracting, setUserInteracting] = useState(false);
  const reducedMotion = usePrefersReducedMotion();
  const { isMobile } = useViewportFlags();
  const pointerOffset = useRef({ x: 0, y: 0 });

  useEffect(() => {
    setWebglOk(checkWebGLSupport());
  }, []);

  if (!webglOk) {
    return (
      <div className="absolute inset-0 overflow-hidden bg-[#03060d]">
        <img
          src="/assets/lunar-south-pole-earth.png"
          alt="Lunar South Pole horizon with distant Earth"
          className="h-full w-full object-cover opacity-75"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-[#03060d] via-[#03060d]/35 to-[#03060d]/70" />
      </div>
    );
  }

  return (
    <div
      className="absolute inset-0 touch-pan-y"
      onPointerMove={(e) => {
        const rect = e.currentTarget.getBoundingClientRect();
        pointerOffset.current.x = ((e.clientX - rect.left) / rect.width - 0.5) * 2;
        pointerOffset.current.y = -(((e.clientY - rect.top) / rect.height - 0.5) * 2);
      }}
      onPointerDown={() => {
        if (!isMobile) setUserInteracting(true);
      }}
    >
      <Canvas
        shadows
        dpr={isMobile ? [1, 1.3] : [1, 1.8]}
        camera={{ position: [4.2, 2.5, 5.2], fov: 42 }}
        gl={{ antialias: true, powerPreference: 'high-performance' }}
        onCreated={({ gl }) => {
          gl.domElement.style.touchAction = 'pan-y';
        }}
      >
        <HeroSceneContent
          isMobile={isMobile}
          reducedMotion={reducedMotion}
          pointerOffset={pointerOffset}
          userInteracting={userInteracting}
        />
      </Canvas>
    </div>
  );
}
