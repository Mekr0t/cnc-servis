import type { TwinState } from './twin-state';

export function TwinDiagram({ state, motion }: { state: TwinState; motion: boolean }) {
  const hot = state.coolingLimited || state.heat >= 0.25;
  return (
    <svg className="twin-diagram" viewBox="0 0 640 390" aria-hidden="true">
      <path d="M56 301 448 202l140 62-357 98Z" fill="#d5e0e1" opacity=".8" />
      <path d="m88 276 298-79 161 66-300 85Z" fill="#a0b5b9" stroke="#264651" strokeWidth="2" />
      <path d="M88 276v28l159 62v-18Z" fill="#31515b" stroke="#264651" strokeWidth="2" />
      <path d="M247 348v18l300-84v-19Z" fill="#526f78" stroke="#264651" strokeWidth="2" />
      <path d="m129 130 106-28 55 21-105 30Z" fill="#91aaaf" stroke="#284b55" strokeWidth="2" />
      <path d="M129 130v139l56 22V153Z" fill="#36565f" stroke="#284b55" strokeWidth="2" />
      <path d="M185 153v138l105-30V123Z" fill="#618089" stroke="#284b55" strokeWidth="2" />
      <path d="m235 273 132-36 103 43-130 36Z" fill="#99b1b5" stroke="#284b55" strokeWidth="2" />
      <path d="M235 273v13l105 43v-13l130-36v14L340 329Z" fill="#496974" stroke="#284b55" strokeWidth="2" />
      <path d="m257 272 85 35m-47-46 85 35m-48-46 85 35m-49-46 85 35"
        stroke="#456571" fill="none" strokeWidth="2" />
      <path d="m320 260 53-14 40 17-54 15Z" fill="#c7d2ca" stroke="#485e5c" strokeWidth="2" />
      <path d="M320 260v11l39 17v-10l54-15v11l-54 14Z" fill="#778c80" stroke="#485e5c" strokeWidth="2" />
      <path d="m160 117 163-47 117 48-163 48Z" fill="#acc0c0" stroke="#264651" strokeWidth="2" />
      <path d="M160 117v37l117 45v-33Z" fill="#476973" stroke="#264651" strokeWidth="2" />
      <path d="M277 166v33l163-48v-33Z" fill="#62828a" stroke="#264651" strokeWidth="2" />
      <path d="m342 139 76-22 8 4-76 23Z" fill="#23454e" />
      <path d="m350 148 76-22m-76 30 76-22" stroke="#30505a" strokeWidth="2" />
      <path d="M327 187v28c0 12 53 13 53 0v-44Z" fill="#426775" stroke="#24424c" strokeWidth="2" />
      <ellipse cx="353.5" cy="214" rx="26.5" ry="9" fill="#94abb0" stroke="#284750" strokeWidth="2" />
      <ellipse className="twin-diagram-heat" cx="353.5" cy="215" rx="33" ry="15"
        fill={hot ? '#ee833e' : '#209384'} fillOpacity={0.1 + state.heat * 0.36} />
      <ellipse cx="353.5" cy="215" rx="20" ry="6" fill="none" stroke={hot ? '#ae5123' : '#288977'}
        strokeWidth={2 + state.heat * 3} />
      <path d="M346 215v42l7 10 8-10v-42Z" fill={state.toolColor} stroke="#264651" strokeWidth="1.5" />
      <path d="m348 224 10-3m-10 13 10-3m-10 13 10-3m-10 13 10-3"
        className={motion && state.revolutionsPerSecond > 0 ? 'twin-tool-motion' : undefined} fill="none" stroke="#eef8f3" strokeWidth="2" strokeDasharray="4 2"
        style={motion && state.revolutionsPerSecond > 0 ? { animationDuration: 1 / state.revolutionsPerSecond + 's' } : undefined} />
      {state.urgent && <ellipse className={motion ? 'twin-warning-motion' : undefined}
        cx="353.5" cy="215" rx="41" ry="17" fill="none" stroke="#ac352c" strokeWidth="4" strokeDasharray="6 4" />}
    </svg>
  );
}
