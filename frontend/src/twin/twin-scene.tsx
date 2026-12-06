import { Html } from '@react-three/drei';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { useEffect, useRef } from 'react';
import { OrthographicCamera, type Group, type Mesh } from 'three';
import { Priority } from '@/components/status-badge';
import type { TwinState } from './twin-state';

type Dimensions = [number, number, number];
const frame = '#28434c';
const enamel = '#8aa5aa';
const steel = '#a0a9ad';
const brightSteel = '#d4dcdc';
const recess = '#192c32';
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

function FirstFrame({ onReady }: { onReady: () => void }) {
  const frame = useRef<number | null>(null);
  useFrame(() => {
    if (frame.current === null) frame.current = requestAnimationFrame(onReady);
  });
  useEffect(() => () => {
    if (frame.current !== null) cancelAnimationFrame(frame.current);
    frame.current = null;
  }, []);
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
      <mesh position={[0, 2.04, 0]}>
        <cylinderGeometry args={[0.34, 0.31, 0.36, 24]} />
        <meshStandardMaterial color={steel} metalness={0.4} roughness={0.48} />
      </mesh>
      <mesh position={[0, 1.88, 0]}>
        <cylinderGeometry args={[0.33, 0.33, 0.07, 24]} />
        <meshStandardMaterial color={frame} metalness={0.3} roughness={0.6} />
      </mesh>
      <mesh position={[0, 1.834, 0]}>
        <cylinderGeometry args={[0.295, 0.295, 0.036, 24]} />
        <meshStandardMaterial color={glow} emissive={glow} emissiveIntensity={0.25 + 2.2 * state.heat} />
      </mesh>
      <mesh position={[0, 1.758, 0]}>
        <cylinderGeometry args={[0.215, 0.14, 0.14, 24]} />
        <meshStandardMaterial color={brightSteel} metalness={0.45} roughness={0.42} />
      </mesh>
      <group ref={tool} position={[0, 1.52, 0]}>
        <mesh>
          <cylinderGeometry args={[0.105, 0.093, 0.57, 16]} />
          <meshStandardMaterial color={state.toolColor} metalness={0.2} roughness={0.48} />
        </mesh>
        {[0, 1, 2].map((index) => <group key={index} rotation={[0, index * tau / 3, 0]}>
          <mesh position={[0.1, 0, 0]} rotation={[0, 0, -0.15]}>
            <boxGeometry args={[0.05, 0.48, 0.06]} />
            <meshStandardMaterial color={index === 0 ? brightSteel : frame} roughness={0.52} />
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
      {[-1.63, 1.63].map((x) => [-0.87, 0.87].map((z) => (
        <Block key={`${x}/${z}`} position={[x, 0.07, z]} size={[0.6, 0.14, 0.44]} color={recess} />
      )))}
      <Block position={[0, 0.24, 0]} size={[4.45, 0.32, 2.65]} color={frame} />
      <Block position={[0, 0.44, 0]} size={[4.25, 0.14, 2.52]} color={steel} />
      <Block position={[-1.42, 1.53, -0.38]} size={[0.9, 2.07, 1.15]} color={frame} />
      <Block position={[-1.42, 1.59, 0.215]} size={[0.54, 1.72, 0.05]} color={enamel} />
      {[-1.59, -1.25].map((x) => (
        <Block key={x} position={[x, 1.59, 0.25]} size={[0.04, 1.57, 0.035]} color={steel} />
      ))}
      <Block position={[-0.48, 2.53, 0.05]} size={[2.76, 0.54, 1.35]} color={enamel} />
      <Block position={[-0.48, 2.8, 0.05]} size={[2.7, 0.05, 1.29]} color={brightSteel} />
      <Block position={[0.53, 2.32, 0.12]} size={[0.82, 0.35, 0.83]} color={frame} />
      <Block position={[-0.62, 2.55, 0.745]} size={[0.94, 0.28, 0.05]} color={recess} />
      <Block position={[-0.74, 2.56, 0.773]} size={[0.51, 0.15, 0.014]} color="#527877" />
      {[0, 1, 2].map((index) => (
        <Block key={index} position={[-0.36 + index * 0.09, 2.55, 0.773]} size={[0.045, 0.05, 0.014]} color={steel} />
      ))}
      <Block position={[0.52, 0.58, 0.14]} size={[1.72, 0.15, 1.48]} color={frame} />
      <Block position={[0.52, 0.71, 0.14]} size={[2.06, 0.15, 1.68]} color={steel} />
      {[-0.4, -0.15, 0.1, 0.35, 0.6].map((z) => (
        <Block key={z} position={[0.52, 0.79, z]} size={[1.92, 0.011, 0.034]} color={frame} />
      ))}
      <Block position={[0.52, 0.829, 0.12]} size={[1.26, 0.075, 0.82]} color={frame} />
      {[-0.48, 0.48].map((x) => (
        <Block key={x} position={[0.52 + x, 0.952, 0.12]} size={[0.17, 0.18, 0.73]} color={steel} />
      ))}
      <Block position={[0.52, 0.974, 0.12]} size={[0.8, 0.215, 0.64]} color={brightSteel} />
      <ToolAssembly state={state} motion={motion} />
    </>
  );
}

export function TwinScene({ state, motion, onReady, onUnavailable }: {
  state: TwinState; motion: boolean; onReady: () => void; onUnavailable: () => void;
}) {
  return (
    <Canvas orthographic dpr={[1, 1.5]} frameloop={motion ? 'always' : 'demand'}
      gl={{ antialias: true, powerPreference: 'low-power' }}>
      <CameraFit />
      <FirstFrame onReady={onReady} />
      <ContextWatcher onUnavailable={onUnavailable} />
      <ambientLight intensity={1.35} />
      <directionalLight position={[4, 7, 5]} intensity={2} />
      <directionalLight position={[-4, 3, -3]} intensity={0.7} />
      <MillingMachine state={state} motion={motion} />
      <gridHelper args={[10, 20, '#91a5a9', '#c5d0d1']} />
    </Canvas>
  );
}
