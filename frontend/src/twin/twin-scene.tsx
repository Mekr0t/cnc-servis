import { Html } from '@react-three/drei';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { useEffect, useRef } from 'react';
import { OrthographicCamera, type Group, type Mesh } from 'three';
import { Priority } from '@/components/status-badge';
import { TwinDiagram } from './twin-diagram';
import type { TwinState } from './twin-state';

type Dimensions = [number, number, number];
const dark = '#344f59';
const steel = '#8fa7ad';
const light = '#b7c8c9';
const tau = Math.PI * 2;

function Block({ position, size, color }: { position: Dimensions; size: Dimensions; color: string }) {
  return (
    <mesh position={position}>
      <boxGeometry args={size} />
      <meshStandardMaterial color={color} roughness={0.78} />
    </mesh>
  );
}

function CameraFit() {
  const { camera, size, invalidate } = useThree();
  useEffect(() => {
    if (!(camera instanceof OrthographicCamera)) return;
    camera.position.set(6, 4.65, 8);
    camera.lookAt(0, 1.48, 0);
    camera.zoom = Math.min(size.width / 6.05, size.height / 4.05);
    camera.updateProjectionMatrix();
    invalidate();
  }, [camera, invalidate, size.height, size.width]);
  return null;
}

function ContextWatcher({ onUnavailable }: { onUnavailable: () => void }) {
  const { gl } = useThree();
  useEffect(() => {
    const canvas = gl.domElement;
    const lost = (event: Event) => {
      event.preventDefault();
      onUnavailable();
    };
    canvas.addEventListener('webglcontextlost', lost);
    return () => canvas.removeEventListener('webglcontextlost', lost);
  }, [gl, onUnavailable]);
  return null;
}

function ToolAssembly({ state, motion }: { state: TwinState; motion: boolean }) {
  const tool = useRef<Group>(null);
  const warning = useRef<Mesh>(null);
  const pulse = useRef(0);
  const glow = state.coolingLimited || state.heat >= 0.25 ? '#f2772d' : '#189885';

  useFrame((_, delta) => {
    if (!motion) return;
    const dt = Math.min(delta, 0.05);
    if (tool.current) {
      tool.current.rotation.y = (tool.current.rotation.y + dt * state.revolutionsPerSecond * tau) % tau;
    }
    if (warning.current) {
      pulse.current = (pulse.current + dt * Math.PI) % tau;
      warning.current.scale.setScalar(1 + Math.sin(pulse.current) * 0.12);
    }
  });

  return (
    <group position={[0.52, 0, 0.12]}>
      <mesh position={[0, 2.03, 0]}>
        <cylinderGeometry args={[0.34, 0.31, 0.39, 24]} />
        <meshStandardMaterial color={dark} metalness={0.25} roughness={0.65} />
      </mesh>
      <mesh position={[0, 1.86, 0]}>
        <cylinderGeometry args={[0.31, 0.31, 0.12, 24]} />
        <meshStandardMaterial color={glow} emissive={glow} emissiveIntensity={0.25 + 2.2 * state.heat} />
      </mesh>
      <group ref={tool} position={[0, 1.52, 0]}>
        <mesh>
          <cylinderGeometry args={[0.11, 0.095, 0.61, 12]} />
          <meshStandardMaterial color={state.toolColor} roughness={0.55} />
        </mesh>
        {[0, 1, 2].map((index) => <group key={index} rotation={[0, index * tau / 3, 0]}>
          <mesh position={[0.1, 0, 0]} rotation={[0, 0, -0.15]}>
            <boxGeometry args={[0.05, 0.48, 0.06]} />
            <meshStandardMaterial color={index === 0 ? '#e2eee4' : state.toolColor} />
          </mesh>
        </group>)}
      </group>
      {state.urgent && <>
        <mesh ref={warning} position={[0, 1.84, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.49, 0.024, 8, 36]} />
          <meshBasicMaterial color="#c44538" />
        </mesh>
        <Html center position={[0.94, 1.84, 0]} pointerEvents="none">
          <span className="twin-spindle-label"><Priority value={state.urgent} /> Spindle warning</span>
        </Html>
      </>}
    </group>
  );
}

function MillingMachine({ state, motion }: { state: TwinState; motion: boolean }) {
  return (
    <>
      <Block position={[0, 0.19, 0]} size={[4.45, 0.38, 2.65]} color={dark} />
      <Block position={[0, 0.44, 0]} size={[4.25, 0.14, 2.52]} color={steel} />
      <Block position={[-1.42, 1.53, -0.38]} size={[0.9, 2.07, 1.15]} color={dark} />
      <Block position={[-1.42, 1.59, 0.215]} size={[0.54, 1.72, 0.05]} color={steel} />
      <Block position={[-0.48, 2.53, 0.05]} size={[2.76, 0.54, 1.35]} color={steel} />
      <Block position={[0.53, 2.32, 0.12]} size={[0.82, 0.35, 0.83]} color={dark} />
      <Block position={[-0.16, 2.57, 0.74]} size={[1.3, 0.25, 0.04]} color={dark} />
      <Block position={[0.52, 0.66, 0.14]} size={[2.06, 0.26, 1.68]} color={steel} />
      {[-0.4, -0.15, 0.1, 0.35, 0.6].map((z) => (
        <Block key={z} position={[0.52, 0.795, z]} size={[1.92, 0.011, 0.034]} color={dark} />
      ))}
      <Block position={[0.52, 0.96, 0.12]} size={[0.8, 0.28, 0.64]} color={light} />
      <ToolAssembly state={state} motion={motion} />
    </>
  );
}

export function TwinScene({ state, motion, onUnavailable }: { state: TwinState; motion: boolean; onUnavailable: () => void }) {
  return (
    <Canvas orthographic dpr={[1, 1.5]} frameloop={motion ? 'always' : 'demand'}
      gl={{ antialias: true, powerPreference: 'low-power' }}
      fallback={<TwinDiagram state={state} motion={motion} />}>
      <CameraFit />
      <ContextWatcher onUnavailable={onUnavailable} />
      <ambientLight intensity={1.35} />
      <directionalLight position={[4, 7, 5]} intensity={2} />
      <directionalLight position={[-4, 3, -3]} intensity={0.7} />
      <MillingMachine state={state} motion={motion} />
      <gridHelper args={[12, 24, '#8ba4aa', '#c4d2d3']} />
    </Canvas>
  );
}
