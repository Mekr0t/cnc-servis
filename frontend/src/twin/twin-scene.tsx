import { Html, OrbitControls } from '@react-three/drei';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import {
  useEffect, useImperativeHandle, useLayoutEffect, useRef, type ComponentRef, type KeyboardEvent, type RefObject,
} from 'react';
import { MathUtils, type Group, type Mesh } from 'three';
import { Priority } from '@/components/status-badge';
import type { TwinState } from './twin-state';

import { axisRotation, spindleGlow, spindleParts, toolPart, type Part, type TwinModel } from './twin-model';

const tau = Math.PI * 2;
const cameraPosition = [6, 4.65, 8] as const;
const cameraTarget: [number, number, number] = [0, 1.48, 0];
const minZoom = 0.7;
const maxZoom = 2.6;
const zoomStep = 1.2;
const orbitStep = Math.PI / 12;
const cameraKeys = {
  ArrowLeft: [-orbitStep, 0], ArrowRight: [orbitStep, 0],
  ArrowUp: [0, -orbitStep], ArrowDown: [0, orbitStep],
} as const;
type Orbit = ComponentRef<typeof OrbitControls>;

export type CameraActions = {
  reset: () => void;
  zoomBy: (direction: 1 | -1) => void;
};

function ModelPart({ part }: { part: Part }) {
  return (
    <mesh position={part.center} rotation={part.kind === 'cylinder' ? axisRotation(part.axis) : undefined}>
      {part.kind === 'box' ? <boxGeometry args={part.size} />
        : <cylinderGeometry args={[...part.radii, part.height, 24]} />}
      <meshStandardMaterial color={part.color} roughness={0.72} />
    </mesh>
  );
}

function CameraControls({ orbit, actions, interactive }: {
  orbit: RefObject<Orbit | null>; actions: RefObject<CameraActions | null>; interactive: boolean;
}) {
  const { camera, size, invalidate } = useThree();
  const fitZoom = Math.min(size.width / 6.05, size.height / 4.35) || 1;
  const lastFit = useRef<number | null>(null);

  useLayoutEffect(() => {
    lastFit.current = null;
    camera.position.set(...cameraPosition);
    camera.lookAt(...cameraTarget);
    orbit.current?.update();
  }, [camera, orbit]);

  useLayoutEffect(() => {
    const zoomFactor = lastFit.current === null ? 1 : camera.zoom / lastFit.current;
    lastFit.current = fitZoom;
    camera.zoom = fitZoom * zoomFactor;
    camera.updateProjectionMatrix();
    invalidate();
  }, [camera, fitZoom, invalidate]);

  useImperativeHandle(actions, () => ({
    reset() {
      camera.position.set(...cameraPosition);
      camera.zoom = fitZoom;
      camera.updateProjectionMatrix();
      orbit.current?.update();
      invalidate();
    },
    zoomBy(direction) {
      camera.zoom = MathUtils.clamp(camera.zoom * zoomStep ** direction, fitZoom * minZoom, fitZoom * maxZoom);
      camera.updateProjectionMatrix();
      invalidate();
    },
  }), [camera, fitZoom, invalidate, orbit]);

  return <OrbitControls ref={orbit} target={cameraTarget} enabled={interactive} enablePan={false} enableDamping={false}
    minZoom={fitZoom * minZoom} maxZoom={fitZoom * maxZoom}
    minPolarAngle={Math.PI / 12} maxPolarAngle={Math.PI / 2 - 0.06} />;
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
          <mesh position={[0.097, 0, 0]} rotation={[0, 0, -0.027]}>
            <boxGeometry args={[0.012, 0.34, 0.026]} />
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

export function TwinScene({ model, state, motion, interactive, cameraActions, onReady, onUnavailable }: {
  model: TwinModel; state: TwinState; motion: boolean; onReady: () => void; onUnavailable: () => void;
  interactive: boolean; cameraActions: RefObject<CameraActions | null>;
}) {
  const orbit = useRef<Orbit>(null);

  function moveWithKeyboard(event: KeyboardEvent<HTMLDivElement>) {
    const controls = orbit.current;
    if (!interactive || !controls || event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === '+' || event.key === '=' || event.key === '-') {
      event.preventDefault();
      cameraActions.current?.zoomBy(event.key === '-' ? -1 : 1);
      return;
    }
    if (!Object.hasOwn(cameraKeys, event.key)) return;
    event.preventDefault();
    const [azimuth, elevation] = cameraKeys[event.key as keyof typeof cameraKeys];
    if (azimuth !== 0) controls.setAzimuthalAngle(controls.getAzimuthalAngle() + azimuth);
    if (elevation !== 0) controls.setPolarAngle(controls.getPolarAngle() + elevation);
  }

  return (
    <Canvas className="twin-orbit-view" role="group" tabIndex={interactive ? 0 : -1}
      aria-label="3D view. Drag or use the arrow keys to rotate. Pinch, scroll when focused, or press plus and minus to zoom."
      onKeyDown={moveWithKeyboard}
      onPointerDown={(event) => {
        if (event.pointerType === 'mouse' && event.button === 0) event.currentTarget.focus({ preventScroll: true });
      }}
      onWheelCapture={(event) => {
        if (event.currentTarget.ownerDocument.activeElement !== event.currentTarget) event.stopPropagation();
      }}
      orthographic dpr={[1, 1.5]} frameloop={motion ? 'always' : 'demand'}
      gl={{ antialias: true, powerPreference: 'low-power' }}>
      <CameraControls orbit={orbit} actions={cameraActions} interactive={interactive} />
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
