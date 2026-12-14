import { useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';

interface LunarLanderMeshProps {
  position?: [number, number, number];
  scale?: number;
  hoverAmplitude?: number;
  thrusterActive?: boolean;
  reducedMotion?: boolean;
}

export function LunarLanderMesh({
  position = [0, 1.35, 0],
  scale = 1,
  hoverAmplitude = 0.055,
  thrusterActive = true,
  reducedMotion = false,
}: LunarLanderMeshProps) {
  const groupRef = useRef<THREE.Group>(null);
  const plumeRef = useRef<THREE.Mesh>(null);
  const beaconRef = useRef<THREE.Mesh>(null);

  useFrame(({ clock }) => {
    const t = clock.getElapsedTime();
    if (groupRef.current && !reducedMotion) {
      groupRef.current.position.y = position[1] + Math.sin(t * 1.15) * hoverAmplitude;
      groupRef.current.rotation.z = Math.sin(t * 0.7) * 0.024;
      groupRef.current.rotation.x = Math.cos(t * 0.55) * 0.018;
      groupRef.current.rotation.y = Math.sin(t * 0.25) * 0.08;
    }
    if (plumeRef.current && thrusterActive && !reducedMotion) {
      const flicker = 0.92 + Math.sin(t * 28.0) * 0.06 + Math.cos(t * 17.0) * 0.04;
      plumeRef.current.scale.set(flicker, 0.9 + Math.sin(t * 21) * 0.08, flicker);
    }
    if (beaconRef.current && !reducedMotion) {
      const mat = beaconRef.current.material as THREE.MeshStandardMaterial;
      mat.emissiveIntensity = 1.1 + Math.sin(t * 4.2) * 0.7;
    }
  });

  const legAngles = [Math.PI * 0.25, Math.PI * 0.75, Math.PI * 1.25, Math.PI * 1.75];

  return (
    <group ref={groupRef} position={position} scale={scale}>
      {/* Lower Descent Stage — Gold MLI Thermal Foil Octagon */}
      <mesh castShadow receiveShadow position={[0, 0.14, 0]}>
        <cylinderGeometry args={[0.56, 0.62, 0.36, 8]} />
        <meshStandardMaterial
          color="#d49b35"
          metalness={0.82}
          roughness={0.28}
        />
      </mesh>

      {/* Structural Dark Titanium Ring Collar */}
      <mesh castShadow position={[0, 0.34, 0]}>
        <cylinderGeometry args={[0.58, 0.58, 0.06, 8]} />
        <meshStandardMaterial color="#1f2937" metalness={0.75} roughness={0.35} />
      </mesh>

      {/* Upper Avionics & Payload Bus */}
      <mesh castShadow receiveShadow position={[0, 0.56, 0]}>
        <cylinderGeometry args={[0.42, 0.5, 0.38, 8]} />
        <meshStandardMaterial color="#cbd5e1" metalness={0.55} roughness={0.32} />
      </mesh>

      {/* Forward Hazard-Detection LiDAR / Optical Sensor Pod */}
      <group position={[0.38, 0.54, 0.22]} rotation={[0.18, 0.45, 0]}>
        <mesh castShadow>
          <boxGeometry args={[0.18, 0.14, 0.2]} />
          <meshStandardMaterial color="#0f172a" metalness={0.7} roughness={0.3} />
        </mesh>
        <mesh position={[0, -0.02, 0.11]}>
          <cylinderGeometry args={[0.045, 0.045, 0.03, 16]} />
          <meshStandardMaterial color="#22d3ee" emissive="#22d3ee" emissiveIntensity={1.6} />
        </mesh>
      </group>

      {/* Top Deck Instrumentation Plate */}
      <mesh castShadow position={[0, 0.77, 0]}>
        <cylinderGeometry args={[0.38, 0.41, 0.05, 8]} />
        <meshStandardMaterial color="#334155" metalness={0.7} roughness={0.35} />
      </mesh>

      {/* High-Gain Parabolic S-Band Dish */}
      <group position={[-0.16, 0.98, -0.08]} rotation={[0.45, 0.2, 0.25]}>
        <mesh castShadow position={[0, -0.1, 0]}>
          <cylinderGeometry args={[0.02, 0.025, 0.22, 10]} />
          <meshStandardMaterial color="#94a3b8" metalness={0.8} roughness={0.3} />
        </mesh>
        <mesh castShadow rotation={[Math.PI, 0, 0]}>
          <sphereGeometry args={[0.24, 24, 12, 0, Math.PI * 2, 0, 0.72]} />
          <meshStandardMaterial color="#e2e8f0" metalness={0.4} roughness={0.35} side={THREE.DoubleSide} />
        </mesh>
        <mesh position={[0, 0.11, 0]}>
          <cylinderGeometry args={[0.01, 0.015, 0.16, 8]} />
          <meshStandardMaterial color="#cbd5e1" metalness={0.7} roughness={0.3} />
        </mesh>
      </group>

      {/* Side Solar Wing Arrays */}
      {[-1, 1].map((side) => (
        <group key={side} position={[side * 0.78, 0.56, 0]} rotation={[0.25, 0, side * -0.12]}>
          <mesh castShadow position={[side * -0.22, 0, 0]}>
            <boxGeometry args={[0.22, 0.03, 0.05]} />
            <meshStandardMaterial color="#64748b" metalness={0.8} roughness={0.3} />
          </mesh>
          <mesh castShadow>
            <boxGeometry args={[0.56, 0.025, 0.34]} />
            <meshStandardMaterial color="#0b1b3a" metalness={0.65} roughness={0.2} />
          </mesh>
        </group>
      ))}

      {/* Telemetry Beacon */}
      <mesh ref={beaconRef} position={[0.22, 0.86, 0.14]}>
        <sphereGeometry args={[0.032, 12, 12]} />
        <meshStandardMaterial color="#22d3ee" emissive="#22d3ee" emissiveIntensity={1.5} />
      </mesh>

      {/* Descent Engine Nozzle Bell */}
      <mesh castShadow position={[0, -0.16, 0]}>
        <cylinderGeometry args={[0.13, 0.24, 0.28, 20, 1, true]} />
        <meshStandardMaterial
          color="#334155"
          metalness={0.88}
          roughness={0.25}
          side={THREE.DoubleSide}
        />
      </mesh>

      {/* Subtle Thruster Exhaust Cone */}
      {thrusterActive && (
        <mesh ref={plumeRef} position={[0, -0.68, 0]}>
          <coneGeometry args={[0.36, 0.85, 20, 1, true]} />
          <meshBasicMaterial
            color="#38bdf8"
            transparent
            opacity={0.22}
            depthWrite={false}
            side={THREE.DoubleSide}
          />
        </mesh>
      )}

      {/* 4 Articulated Landing Legs + Circular Footpads */}
      {legAngles.map((ang, idx) => {
        const cos = Math.cos(ang);
        const sin = Math.sin(ang);
        return (
          <group key={idx}>
            {/* Primary diagonal strut */}
            <mesh
              castShadow
              position={[cos * 0.68, -0.22, sin * 0.68]}
              rotation={[sin * 0.62, 0, -cos * 0.62]}
            >
              <cylinderGeometry args={[0.024, 0.028, 0.88, 10]} />
              <meshStandardMaterial color="#94a3b8" metalness={0.82} roughness={0.28} />
            </mesh>
            {/* Secondary upper brace */}
            <mesh
              castShadow
              position={[cos * 0.56, 0.03, sin * 0.56]}
              rotation={[sin * 1.15, 0, -cos * 1.15]}
            >
              <cylinderGeometry args={[0.016, 0.016, 0.5, 8]} />
              <meshStandardMaterial color="#64748b" metalness={0.78} roughness={0.32} />
            </mesh>
            {/* Footpad */}
            <mesh castShadow receiveShadow position={[cos * 0.92, -0.58, sin * 0.92]}>
              <cylinderGeometry args={[0.13, 0.15, 0.04, 16]} />
              <meshStandardMaterial color="#475569" metalness={0.7} roughness={0.4} />
            </mesh>
          </group>
        );
      })}
    </group>
  );
}
