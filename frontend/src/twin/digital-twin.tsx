import {
  Component, lazy, Suspense, useCallback, useEffect, useId, useRef, useState, useSyncExternalStore, type ReactNode,
} from 'react';
import { Priority } from '@/components/status-badge';
import { decimal, wholeNumber } from '@/lib/formats';
import { HDF_DELTA_T_K } from '@/lib/telemetry-limits';
import { TOOL_LIFE_MIN } from '@/lib/what-if-limits';
import { TwinDiagram } from './twin-diagram';
import { getTwinModel } from './twin-model';
import type { CameraActions } from './twin-scene';
import { describeTwin, type TwinPriority, type TwinReading } from './twin-state';

const ThreeScene = lazy(async () => ({ default: (await import('./twin-scene')).TwinScene }));
const reducedMotionQuery = '(prefers-reduced-motion: reduce)';

function watchMotionPreference(listener: () => void) {
  const query = window.matchMedia?.(reducedMotionQuery);
  query?.addEventListener('change', listener);
  return () => query?.removeEventListener('change', listener);
}

function reducedMotion() {
  return window.matchMedia?.(reducedMotionQuery)?.matches ?? false;
}

function supports3D() {
  if (typeof document === 'undefined') return false;
  try {
    const context = document.createElement('canvas').getContext('webgl2', { failIfMajorPerformanceCaveat: true });
    if (!context) return false;
    context.getExtension('WEBGL_lose_context')?.loseContext();
    return true;
  } catch {
    return false;
  }
}

class SceneBoundary extends Component<{ children: ReactNode; onUnavailable: () => void }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch() {
    this.props.onUnavailable();
  }

  render() {
    return this.state.failed ? null : this.props.children;
  }
}

type TwinProps = {
  title: string;
  machineModel?: string;
  reading: TwinReading;
  priority?: TwinPriority | null;
  toolChanges?: number;
  readingLabel?: string;
  spindleAvailable?: boolean;
};

export function DigitalTwin({ title, machineModel, reading, priority, toolChanges, readingLabel, spindleAvailable = true }: TwinProps) {
  const heading = useId();
  const viewport = useRef<HTMLDivElement>(null);
  const cameraActions = useRef<CameraActions>(null);
  const [hardware3D] = useState(supports3D);
  const [render3D, setRender3D] = useState(hardware3D);
  const [mount3D, setMount3D] = useState(hardware3D);
  const [sceneReady, setSceneReady] = useState(false);
  const [playing, setPlaying] = useState(true);
  const [visible, setVisible] = useState(() => typeof IntersectionObserver === 'undefined');
  const [hasBeenVisible, setHasBeenVisible] = useState(visible);
  const prefersReduced = useSyncExternalStore(watchMotionPreference, reducedMotion, () => true);
  const showScene = useCallback(() => setSceneReady(true), []);
  const useFallback = useCallback(() => {
    setRender3D(false);
    setMount3D(false);
    setSceneReady(false);
  }, []);
  const state = describeTwin(reading, priority, spindleAvailable);
  const model = getTwinModel(machineModel);
  const modelName = model.id === 'generic' ? model.label : `${model.id} · ${model.label}`;
  const canMove = state.revolutionsPerSecond > 0 || state.urgent !== null;
  const motion = playing && !prefersReduced && visible && canMove;
  const show3D = render3D && sceneReady;

  function switchView() {
    if (!render3D) setMount3D(true);
    setRender3D(!render3D);
  }

  useEffect(() => {
    if (!viewport.current || typeof IntersectionObserver === 'undefined') return;
    const observer = new IntersectionObserver(([entry]) => {
      setVisible(entry.isIntersecting);
      if (entry.isIntersecting) setHasBeenVisible(true);
    });
    observer.observe(viewport.current);
    return () => observer.disconnect();
  }, []);

  return (
    <section className="machine-panel twin-panel" aria-labelledby={heading} data-machine-model={model.id}>
      <header className="twin-header">
        <div>
          <h2 id={heading}>{title}</h2>
          <p className="twin-model-name">{modelName}</p>
          {readingLabel && <p className="machine-muted">{readingLabel}</p>}
        </div>
        <div className="twin-controls">
          {hardware3D && <button type="button" onClick={switchView}>
            {render3D ? 'Use 2D view' : 'Use 3D view'}
          </button>}
          {show3D && <>
            <div className="twin-zoom-controls" role="group" aria-label="3D zoom">
              <button type="button" aria-label="Zoom out" onClick={() => cameraActions.current?.zoomBy(-1)}>−</button>
              <button type="button" aria-label="Zoom in" onClick={() => cameraActions.current?.zoomBy(1)}>+</button>
            </div>
            <button type="button" onClick={() => cameraActions.current?.reset()}>Reset view</button>
          </>}
          {!prefersReduced && canMove && <button type="button" onClick={() => setPlaying((value) => !value)}>
            {playing ? 'Pause motion' : 'Resume motion'}
          </button>}
        </div>
      </header>
      <div className="twin-layout">
        <div className="twin-viewport" ref={viewport}>
          <TwinDiagram model={model} state={state} motion={motion && !show3D} />
          {mount3D && hasBeenVisible && <div className="twin-scene-layer" data-visible={show3D} inert={!show3D}>
            <SceneBoundary onUnavailable={useFallback}>
              <Suspense fallback={null}>
                <ThreeScene model={model} state={state} motion={motion && render3D}
                  interactive={show3D} cameraActions={cameraActions}
                  onReady={showScene} onUnavailable={useFallback} />
              </Suspense>
            </SceneBoundary>
          </div>}
        </div>
        <dl className="twin-readings">
          <div><dt>Spindle speed</dt><dd>{decimal.format(state.rpm)} rpm
            {!spindleAvailable && <span>Spindle animation paused</span>}</dd></div>
          <div data-warning={state.coolingLimited}><dt>Cooling margin (ΔT)</dt>
            <dd>{decimal.format(state.delta)} K<span>{state.coolingLimited ? 'Below' : 'At or above'} {HDF_DELTA_T_K} K reference</span></dd></div>
          <div><dt>Process temperature</dt><dd>{decimal.format(state.process)} °C</dd></div>
          <div><dt>Tool wear</dt><dd><span className="twin-tool-swatch" aria-hidden="true" style={{ backgroundColor: state.toolColor }} />
            {decimal.format(state.wear)} / {TOOL_LIFE_MIN} min<span>{state.toolState}</span></dd></div>
          {toolChanges !== undefined && <div><dt>Tool changes</dt><dd>{wholeNumber.format(toolChanges)}</dd></div>}
          <div data-warning={state.urgent !== null}><dt>Recommendation priority</dt>
            <dd>{priority ? <Priority value={priority} /> : priority === null ? 'No open recommendation' : 'Unavailable'}
              {state.urgent && <span>Spindle warning</span>}</dd></div>
        </dl>
      </div>
    </section>
  );
}
