export type TimeOfDay = 'dawn' | 'day' | 'dusk' | 'night';

export function timeOfDay(hour: number): TimeOfDay {
  if (hour >= 5 && hour < 10) return 'dawn';
  if (hour >= 10 && hour < 16) return 'day';
  if (hour >= 16 && hour < 19) return 'dusk';
  return 'night';
}

const palm = (x: number, y: number, s: number) => (
  <g key={x} transform={`translate(${x} ${y}) scale(${s})`}>
    <path d="M-3 0C-1-34 2-62 9-92l5 1C8-60 6-32 6 0Z" />
    <path d="M11-92c-16-14-34-10-44 6 16-7 29-6 44-6ZM11-92c-9-20-28-25-42-16 17 1 29 6 42 16ZM11-92c3-20 20-30 37-23-16 3-26 10-37 23ZM11-92c16-12 35-7 43 10-15-8-28-10-43-10ZM11-92c12 2 22 14 20 32-5-14-11-23-20-32ZM11-92c-13 2-24 14-22 32 6-14 13-23 22-32Z" />
  </g>
);

const reeds = Array.from({ length: 46 }, (_, i) => {
  const left = i < 23;
  const n = left ? i : i - 23;
  const x = left ? n * 21 - 10 : 1130 + n * 22;
  const height = 70 + ((i * 37) % 62) + (left ? 22 - n : n) * 2.400;
  const lean = ((i * 53) % 34) - 10;
  return { x, height, lean };
});

/** A river in the delta, drawn in the light of the visitor's own hour. */
const Scene = () => (
  <svg className="scene" viewBox="0 0 1600 600" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
    <defs>
      <linearGradient id="water" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="var(--water-1)" />
        <stop offset="1" stopColor="var(--water-2)" />
      </linearGradient>
      <radialGradient id="halo">
        <stop offset="0" stopColor="var(--sun)" stopOpacity=".55" />
        <stop offset="1" stopColor="var(--sun)" stopOpacity="0" />
      </radialGradient>
    </defs>

    <circle cx="930" cy="232" r="250" fill="url(#halo)" />
    <circle cx="930" cy="232" r="66" fill="var(--sun)" />
    <g className="birds" fill="none" stroke="var(--near)" strokeWidth="3" strokeLinecap="round">
      <path d="M690 176q10-11 18 0 8-11 18 0M742 150q8-9 14 0 7-9 14 0M640 146q7-8 12 0 6-8 12 0" />
    </g>

    <path fill="var(--far)" d="M0 322c70-28 118-20 170-34s96 8 150-6 92-26 152-8 104 18 160 6 118-20 176-6 108 22 170 10 108-28 170-16 96 24 160 10 104-22 160-8 86 14 132 8v92H0Z" />
    <g fill="var(--mid)">
      <path d="M0 340c40-34 84-40 126-18 30-34 84-36 112-6 34-20 74-12 92 14 46-12 92 6 130 22 34 6 64 10 92 20H0ZM1600 336c-44-36-96-34-130-8-30-32-88-30-112 2-36-18-76-8-94 16-50-6-96 8-140 26H1600Z" />
      {palm(214, 352, 1.150)}
      {palm(372, 360, .9)}
      {palm(1290, 356, 1.100)}
      {palm(1446, 348, 1.350)}
      {palm(1180, 366, .7)}
      <path d="M262 368v-26l-14 2 42-34 46 32-13-1v27ZM1342 368v-26l-14 2 42-34 46 32-13-1v27Z" />
    </g>

    <rect y="366" width="1600" height="234" fill="url(#water)" />
    <g fill="var(--sun)" className="glints">
      <rect x="872" y="376" width="116" height="5" rx="2.500" opacity=".9" />
      <rect x="890" y="394" width="92" height="5" rx="2.500" opacity=".75" />
      <rect x="858" y="414" width="130" height="6" rx="3" opacity=".6" />
      <rect x="902" y="438" width="84" height="6" rx="3" opacity=".5" />
      <rect x="866" y="466" width="140" height="7" rx="3.500" opacity=".36" />
      <rect x="896" y="500" width="96" height="7" rx="3.500" opacity=".26" />
    </g>
    <g fill="var(--shine)">
      <rect x="420" y="398" width="150" height="3" rx="1.500" />
      <rect x="1080" y="410" width="190" height="3" rx="1.500" />
      <rect x="250" y="436" width="210" height="4" rx="2" />
      <rect x="1120" y="470" width="240" height="4" rx="2" />
      <rect x="520" y="520" width="230" height="4" rx="2" />
    </g>

    <g className="boat">
      <ellipse cx="704" cy="470" rx="150" ry="9" fill="var(--near)" opacity=".28" />
      <path fill="var(--near)" d="M532 412c46 34 106 42 172 42s128-10 180-52c-18 44-54 70-92 70H634c-44 0-82-22-102-60Z" />
      <path fill="var(--sail)" d="M640 446c0-44 24-62 62-62s62 18 62 62c-40 5-84 5-124 0Z" />
      <path fill="none" stroke="var(--near)" strokeWidth="3" opacity=".45" d="M664 447c0-36 8-52 22-60M702 449v-65M740 447c0-36-8-52-22-60" />
      <g fill="var(--near)">
        <circle cx="816" cy="358" r="8" />
        <path d="M800 352q16-16 32 0ZM806 368q10-5 20 0l4 34-4 34h-7l-3-28-5 28h-7l1-34Z" />
        <path d="m822 374 26 22-3 4-25-16Z" />
        <path d="m838 334 4 1 26 142-5 1Z" />
      </g>
    </g>

    <path fill="var(--near)" d="M0 560c130-34 300-26 470 40H0ZM1600 546c-150-26-320-10-500 54h500Z" />
    <g stroke="var(--near)" strokeWidth="3" fill="none">
      {reeds.map(({ x, height, lean }) => (
        <path key={x} d={`M${x} 600q0-${height * .6} ${lean} -${height}`} />
      ))}
    </g>
    <g fill="var(--reed)">
      {reeds.map(({ x, height, lean }, i) => i % 2 === 0 && (
        <ellipse
          key={x}
          cx={x + lean}
          cy={600 - height - 14}
          rx="6"
          ry="27"
          transform={`rotate(${lean * 1.300} ${x + lean} ${600 - height})`}
        />
      ))}
    </g>
  </svg>
);

export default Scene;
