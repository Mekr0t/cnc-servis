import { Html } from '@react-three/drei';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import { useEffect, useRef } from 'react';
import { OrthographicCamera, type Group, type Mesh } from 'three';
import { Priority } from '@/components/status-badge';
import type { TwinState } from './twin-state';

import { axisRotation, spindleGlow, spindleParts, toolPart, type Part, type TwinModel } from './twin-model';

const tau = Math.PI * 2;

function ModelPart({ part }: { part: Part }) {
  return (
    <mesh position={part.center} rotation={part.kind === 'cylinder' ? axisRotation(part.axis) : undefined}>
      {part.kind === 'box' ? <boxGeometry args={part.size} />
        : <cylinderGeometry args={[...part.radii, part.height, 24]} />}
      <meshStandardMaterial color={part.color} roughness={0.72} />
    </mesh>
  );
}

function CameraFit() {
  const { camera, size, invalidate } = useThree();
  useEffect(() => {
    if (!(camera instanceof OrthographicCamera)) return;
    camera.position.set(6, 4.65, 8);
    camera.lookAt(0, 1.48, 0);
    camera.zoom = Math.min(size.width / 6.05, size.height / 4.35);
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

function ToolAssembly({ model, state, motion }: { model: TwinModel; state: TwinState; motion: boolean }) {
  const tool = useRef<Group>(null);
  const warning = useRef<Mesh>(null);
  const pulse = useRef(0);
  const glow = spindleGlow(state.heat, state.coolingLimited);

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
    <group position={model.spindle.center} rotation={axisRotation(model.spindle.axis)} scale={model.spindle.scale}>
      {spindleParts.map(({ y, radii, height, color, glow: lit }) => (
        <mesh key={y} position={[0, y, 0]}>
          <cylinderGeometry args={[...radii, height, 24]} />
          <meshStandardMaterial color={lit ? glow : color} metalness={0.28} roughness={0.5}
            emissive={lit ? glow : '#000000'} emissiveIntensity={0.25 + 2.2 * state.heat} />
        </mesh>
      ))}
      <group ref={tool} position={[0, toolPart.y, 0]}>
        <mesh>
          <cylinderGeometry args={[...toolPart.radii, toolPart.height, 16]} />
          <meshStandardMaterial color={state.toolColor} metalness={0.2} roughness={0.48} />
        </mesh>
        {[0, 1, 2].map((index) => <group key={index} rotation={[0, index * tau / 3, 0]}>
          <mesh position={[0.1, 0, 0]} rotation={[0, 0, -0.15]}>
            <boxGeometry args={[0.04, 0.36, 0.04]} />
            <meshStandardMaterial color={index === 0 ? '#d4dcdc' : '#28434c'} roughness={0.52} />
          </mesh>
        </group>)}
      </group>
      {state.urgent && <>
        <mesh ref={warning} position={[0, -0.4, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <torusGeometry args={[0.49, 0.024, 8, 36]} />
          <meshBasicMaterial color="#c44538" />
        </mesh>
        <Html center position={[0.94, -0.4, 0]} pointerEvents="none">
          <span className="twin-spindle-label"><Priority value={state.urgent} /> Spindle warning</span>
        </Html>
      </>}
    </group>
  );
}

export function TwinScene({ model, state, motion, onReady, onUnavailable }: {
  model: TwinModel; state: TwinState; motion: boolean; onReady: () => void; onUnavailable: () => void;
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
      {model.parts.map((part) => <ModelPart key={part.center.join(',')} part={part} />)}
      <ToolAssembly model={model} state={state} motion={motion} />
      <gridHelper position={[0, -0.01, 0]} args={[10, 20, '#91a5a9', '#c5d0d1']} />
    </Canvas>
  );
}
