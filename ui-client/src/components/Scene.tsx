const palm = (x: number, y: number, s: number) => (
  <g key={x} transform={`translate(${x} ${y}) scale(${s})`}>
    <path d="M-3 0C-1-34 2-62 9-92l5 1C8-60 6-32 6 0Z" />
    <path d="M11-92c-16-14-34-10-44 6 16-7 29-6 44-6ZM11-92c-9-20-28-25-42-16 17 1 29 6 42 16ZM11-92c3-20 20-30 37-23-16 3-26 10-37 23ZM11-92c16-12 35-7 43 10-15-8-28-10-43-10ZM11-92c12 2 22 14 20 32-5-14-11-23-20-32ZM11-92c-13 2-24 14-22 32 6-14 13-23 22-32Z" />
  </g>
);

/** Shapla, the white water lily: the national flower. */
const shapla = (x: number, y: number, s: number) => (
  <g key={`${x}-${y}`} transform={`translate(${x} ${y}) scale(${s})`}>
    <ellipse cx="-34" cy="12" rx="46" ry="11" fill="var(--pad)" />
    <ellipse cx="40" cy="16" rx="38" ry="9" fill="var(--pad)" />
    <g fill="var(--petal-2)">
      {[-74, -48, 48, 74].map(a => <path key={a} transform={`rotate(${a} 0 8)`} d="M0 8C-11-8-9-28 0-42 9-28 11-8 0 8Z" />)}
    </g>
    <g fill="var(--petal)">
      {[-30, 30, 0].map(a => <path key={a} transform={`rotate(${a} 0 8)`} d="M0 8C-12-8-10-32 0-48 10-32 12-8 0 8Z" />)}
    </g>
    <ellipse cy="6" rx="9" ry="5" fill="#f6c445" />
  </g>
);

// Jatiyo Smriti Soudho at Savar: seven nested walls, the tallest and narrowest at the back.
const walls = [[24, 214], [37, 184], [52, 155], [69, 127], [88, 100], [109, 75], [132, 51]];

const memorial = (
  <g transform="translate(930 342)">
    {walls.map(([w, h], i) => (
      <g key={w}>
        <path fill={i % 2 ? 'var(--wall-1)' : 'var(--wall-2)'} d={`M${-w} 0Q${-w * .3} ${-h * .4} 0 ${-h}V0Z`} />
        <path fill={i % 2 ? 'var(--wall-3)' : 'var(--wall-4)'} d={`M${w} 0Q${w * .3} ${-h * .4} 0 ${-h}V0Z`} />
      </g>
    ))}
  </g>
);

/** The flag as a landscape: its red sun over green country, with the memorial, paddy, river and shapla. */
const Scene = () => (
  <svg className="scene" viewBox="0 0 1600 600" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
    <defs>
      <linearGradient id="water" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="var(--water-1)" />
        <stop offset="1" stopColor="var(--water-2)" />
      </linearGradient>
      <linearGradient id="paddy" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="var(--paddy-1)" />
        <stop offset="1" stopColor="var(--paddy-2)" />
      </linearGradient>
      <clipPath id="left-field"><path d="M0 376c180-22 380-18 560 2 40 10 10 34-60 52C380 462 210 500 0 530Z" /></clipPath>
      <clipPath id="right-field"><path d="M1600 372c-150-20-330-18-470 4-50 12-20 36 50 54 130 34 270 66 420 88Z" /></clipPath>
    </defs>

    <circle cx="930" cy="218" r="130" fill="var(--sun)" />
    <g className="birds" fill="none" stroke="var(--petal)" strokeWidth="3" strokeLinecap="round">
      <path d="M700 146q10-11 18 0 8-11 18 0M752 118q8-9 14 0 7-9 14 0M650 112q7-8 12 0 6-8 12 0" />
    </g>

    <path fill="var(--far)" d="M0 322c70-28 118-20 170-34s96 8 150-6 92-26 152-8 104 18 160 22 118-4 176 8 108 12 170 6 108-34 170-22 96 24 160 10 104-22 160-8 86 14 132 8v92H0Z" />
    {memorial}
    <g fill="var(--mid)">
      <path d="M0 346c40-34 84-40 126-18 30-34 84-36 112-6 34-20 74-12 92 14 46-12 92 6 130 14 60-14 110-8 150 2 70-8 130-10 190-6 90-8 170-8 260 2 60-10 110-8 160-10 30-26 74-28 100-8 30-32 88-30 112 2 30-32 74-26 168 8v60H0Z" />
      {palm(204, 356, 1.250)}
      {palm(366, 362, .95)}
      {palm(590, 366, .62)}
      {palm(1290, 360, 1.100)}
      {palm(1446, 352, 1.400)}
      {palm(1176, 368, .74)}
    </g>
    <g>
      <path fill="var(--wall-1)" d="M268 378v-26h62v26ZM1344 376v-26h62v26Z" />
      <path fill="var(--roof)" d="m254 354 20-30h50l20 30ZM1330 352l20-30h50l20 30Z" />
    </g>

    <rect y="372" width="1600" height="228" fill="url(#water)" />
    <g clipPath="url(#left-field)">
      <rect y="350" width="640" height="190" fill="url(#paddy)" />
      <path fill="none" stroke="var(--furrow)" strokeWidth="3" d="M0 394c190-16 380-14 580 0M0 416c190-16 360-18 560-8M0 444c170-16 330-24 500-22M0 478c140-16 280-34 420-38" />
    </g>
    <g clipPath="url(#right-field)">
      <rect x="1040" y="350" width="560" height="190" fill="url(#paddy)" />
      <path fill="none" stroke="var(--furrow)" strokeWidth="3" d="M1600 390c-170-14-330-12-490 0M1600 412c-150-16-300-16-450-4M1600 440c-130-16-260-22-400-18M1600 474c-110-18-220-34-330-40" />
    </g>

    <g fill="var(--sun)">
      <rect x="846" y="382" width="168" height="6" rx="3" opacity=".95" />
      <rect x="872" y="400" width="124" height="6" rx="3" opacity=".8" />
      <rect x="852" y="420" width="150" height="7" rx="3.500" opacity=".62" />
      <rect x="890" y="444" width="96" height="7" rx="3.500" opacity=".46" />
      <rect x="864" y="470" width="134" height="8" rx="4" opacity=".3" />
    </g>
    <g fill="var(--shine)">
      <rect x="590" y="400" width="110" height="3" rx="1.500" />
      <rect x="1060" y="446" width="130" height="4" rx="2" />
      <rect x="470" y="500" width="170" height="4" rx="2" />
      <rect x="1010" y="510" width="220" height="4" rx="2" />
    </g>

    <g className="boat">
      <ellipse cx="704" cy="470" rx="150" ry="9" fill="var(--hull)" opacity=".25" />
      <path fill="var(--hull)" d="M532 412c46 34 106 42 172 42s128-10 180-52c-18 44-54 70-92 70H634c-44 0-82-22-102-60Z" />
      <path fill="var(--sun)" d="M548 424c48 26 100 32 156 32s112-8 162-38l-8 13c-46 25-98 34-154 34s-102-8-146-29Z" />
      <path fill="var(--hood)" d="M640 448c0-44 24-62 62-62s62 18 62 62c-40 5-84 5-124 0Z" />
      <path fill="none" stroke="var(--hull)" strokeWidth="3" opacity=".5" d="M664 449c0-36 8-52 22-60M702 451v-65M740 449c0-36-8-52-22-60" />
      <g fill="var(--hull)">
        <circle cx="816" cy="358" r="8" />
        <path d="M800 352q16-16 32 0ZM806 368q10-5 20 0l4 34-4 34h-7l-3-28-5 28h-7l1-34Z" />
        <path d="m822 374 26 22-3 4-25-16Z" />
        <path d="m838 334 4 1 26 142-5 1Z" />
      </g>
    </g>

    {shapla(602, 546, .8)}
    {shapla(986, 560, 1)}
    {shapla(300, 566, 1.150)}
    {shapla(1290, 556, 1.100)}
    {shapla(1492, 578, .9)}
    {shapla(98, 578, .85)}
  </svg>
);

export default Scene;
