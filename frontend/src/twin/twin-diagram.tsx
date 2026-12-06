import { useId } from 'react';
import type { TwinState } from './twin-state';

export function TwinDiagram({ state, motion }: { state: TwinState; motion: boolean }) {
  const id = useId();
  const steel = `url(#${id}-steel)`;
  const enamel = `url(#${id}-enamel)`;
  const hot = state.coolingLimited || state.heat >= 0.25;
  return (
    <svg className="twin-diagram" viewBox="0 0 640 390" aria-hidden="true">
      <defs>
        <linearGradient id={`${id}-steel`} x1="0" x2="1" y1="0" y2="1">
          <stop stopColor="#e0e7e7" />
          <stop offset=".45" stopColor="#acbec0" />
          <stop offset="1" stopColor="#728b91" />
        </linearGradient>
        <linearGradient id={`${id}-enamel`} x1="0" x2="0" y1="0" y2="1">
          <stop stopColor="#a1b9bd" />
          <stop offset="1" stopColor="#628089" />
        </linearGradient>
      </defs>
      <path d="M45 297 419 194l174 74-367 102Z" fill="#dbe5e6" />
      <path d="m78 311 373-103m-340 117 371-103m-338 117 369-103m-337 117 370-104
        M91 284l181 73M145 269l180 73M199 254l179 73M253 239l178 73M307 224l177 73M361 209l176 73"
        fill="none" stroke="#bdced0" strokeWidth="1" />
      <path d="m110 303 131 54 288-80-134-45Z" fill="#68828a" opacity=".16" />
      <path d="m106 300 32 13v13l-32-13Zm116 44 31 12v13l-31-12Zm272-69 29-8v13l-29 8Z" fill="#223941" />
      <path d="m88 276 298-79 161 66-300 85Z" fill={steel} stroke="#264651" strokeWidth="2" />
      <path d="M88 276v28l159 62v-18Z" fill="#31515b" stroke="#264651" strokeWidth="2" />
      <path d="M247 348v18l300-84v-19Z" fill="#526f78" stroke="#264651" strokeWidth="2" />
      <path d="m100 288 132 51m29 11 273-77" fill="none" stroke="#7d979d" strokeWidth="2" />
      <path d="m129 130 106-28 55 21-105 30Z" fill="#91aaaf" stroke="#284b55" strokeWidth="2" />
      <path d="M129 130v139l56 22V153Z" fill="#36565f" stroke="#284b55" strokeWidth="2" />
      <path d="M185 153v138l105-30V123Z" fill={enamel} stroke="#284b55" strokeWidth="2" />
      <path d="m207 181 62-18v92l-62 17Z" fill="#486773" stroke="#35545f" strokeWidth="1.5" />
      <path d="M219 179v85m39-96v85" fill="none" stroke="#a3b8bd" strokeWidth="4" />
      <path d="m254 292 130-36 65 29-124 43-71-31Z" fill="#314f59" stroke="#284b55" strokeWidth="2" />
      <path d="m235 273 132-36 103 43-130 36Z" fill={steel} stroke="#284b55" strokeWidth="2" />
      <path d="M235 273v13l105 43v-13l130-36v14L340 329Z" fill="#496974" stroke="#284b55" strokeWidth="2" />
      <path d="m257 272 85 35m-47-46 85 35m-48-46 85 35m-49-46 85 35"
        stroke="#456571" fill="none" strokeWidth="2" />
      <path d="m303 272 71-20 62 25-71 21Z" fill="#304e58" stroke="#264651" strokeWidth="2" />
      <path d="m320 260 53-14 40 17-54 15Z" fill="#d5dddd" stroke="#557079" strokeWidth="2" />
      <path d="M320 260v11l39 17v-10l54-15v11l-54 14Z" fill="#859b9e" stroke="#557079" strokeWidth="2" />
      <path d="m306 261 17-5 41 18-17 5Zm79-20 17-4 40 17-17 5Z" fill={steel} stroke="#344f59" strokeWidth="1.5" />
      <path d="m306 261 41 18 17-5v11l-17 5-41-18Zm79-20 40 18 17-5v11l-17 5-12-6v-8l-28-12Z"
        fill="#5b7680" stroke="#344f59" strokeWidth="1.5" />
      <path d="m160 117 163-47 117 48-163 48Z" fill={steel} stroke="#264651" strokeWidth="2" />
      <path d="M160 117v37l117 45v-33Z" fill="#476973" stroke="#264651" strokeWidth="2" />
      <path d="M277 166v33l163-48v-33Z" fill={enamel} stroke="#264651" strokeWidth="2" />
      <path d="m299 167 72-20v17l-72 21Z" fill="#253e47" stroke="#294752" strokeWidth="1.5" />
      <path d="m307 169 39-11v8l-39 11Z" fill="#6d9595" />
      <path d="m353 156 4-1v6l-4 1Zm7-2 4-1v6l-4 1Z" fill="#bccece" />
      <path d="m391 141 35-10m-35 16 35-10m-35 16 35-10" stroke="#486771" strokeWidth="2" />
      <path d="M327 187v26c0 12 53 13 53 0v-41Z" fill={steel} stroke="#24424c" strokeWidth="2" />
      <path d="M334 189v22m38-31v30" stroke="#61818a" strokeWidth="2" />
      <ellipse cx="353.5" cy="214" rx="26.5" ry="9" fill="#456570" stroke="#284750" strokeWidth="2" />
      <ellipse className="twin-diagram-heat" cx="353.5" cy="215" rx="33" ry="15"
        fill={hot ? '#ee833e' : '#209384'} fillOpacity={0.1 + state.heat * 0.36} />
      <ellipse cx="353.5" cy="215" rx="20" ry="6" fill="none" stroke={hot ? '#ae5123' : '#288977'}
        strokeWidth={2 + state.heat * 3} />
      <path d="M340 217v6l7 8h13l7-8v-6c-7 5-20 5-27 0Z" fill={steel} stroke="#344f59" strokeWidth="1.5" />
      <path d="M347 230v27l6 9 7-9v-27Z" fill={state.toolColor} stroke="#264651" strokeWidth="1.5" />
      <path d="m349 235 9-3m-9 10 9-3m-9 10 9-3m-9 10 9-3"
        className={motion && state.revolutionsPerSecond > 0 ? 'twin-tool-motion' : undefined} fill="none" stroke="#eef8f3" strokeWidth="2" strokeDasharray="4 2"
        style={motion && state.revolutionsPerSecond > 0 ? { animationDuration: 1 / state.revolutionsPerSecond + 's' } : undefined} />
      {state.urgent && <ellipse className={motion ? 'twin-warning-motion' : undefined}
        cx="353.5" cy="215" rx="41" ry="17" fill="none" stroke="#ac352c" strokeWidth="4" strokeDasharray="6 4" />}
    </svg>
  );
}
