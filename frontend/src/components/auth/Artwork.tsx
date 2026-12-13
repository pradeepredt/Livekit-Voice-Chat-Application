export function Artwork() {
  return (
    <div className="art" aria-hidden>
      <svg viewBox="0 0 700 490" fill="none">
        <defs>
          <linearGradient id="waves">
            <stop stopColor="#597aff" stopOpacity=".4" />
            <stop offset=".47" stopColor="#8d69ff" />
            <stop offset="1" stopColor="#48bdff" stopOpacity=".6" />
          </linearGradient>
          <linearGradient id="violet" x1="0" y1="0" x2=".8" y2="1">
            <stop stopColor="#cab3ff" />
            <stop offset=".21" stopColor="#a184ff" />
            <stop offset=".55" stopColor="#7556fe" />
            <stop offset=".92" stopColor="#492eec" />
            <stop offset="1" stopColor="#5634fc" />
          </linearGradient>
          <linearGradient id="blue" x1=".2" x2=".65" y2="1">
            <stop stopColor="#b1feff" />
            <stop offset=".25" stopColor="#66e2ff" />
            <stop offset=".76" stopColor="#1caff4" />
            <stop offset="1" stopColor="#378aff" />
          </linearGradient>
          <linearGradient id="rim" x2=".6" y2="1">
            <stop stopColor="white" stopOpacity=".85" />
            <stop offset=".42" stopColor="#fff" stopOpacity=".18" />
            <stop offset="1" stopColor="#ffffff" stopOpacity=".03" />
          </linearGradient>
          <radialGradient id="orb" cx=".3" cy=".18" r=".86">
            <stop stopColor="#e8dfff" />
            <stop offset=".35" stopColor="#ab91ff" />
            <stop offset="1" stopColor="#4f34de" />
          </radialGradient>
          <radialGradient id="light" cx=".36" cy=".22" r=".86">
            <stop stopColor="#fff" />
            <stop offset=".38" stopColor="#8aeaff" />
            <stop offset="1" stopColor="#3473eb" />
          </radialGradient>
          <filter id="shadow" x="-60%" width="220%" y="-60%" height="240%">
            <feDropShadow
              dx="0"
              dy="21"
              stdDeviation="20"
              floodColor="#070548"
              floodOpacity=".64"
            />
          </filter>
          <filter id="gloss" x="-30%" width="160%" y="-30%" height="160%">
            <feGaussianBlur stdDeviation="5" />
          </filter>
          <filter id="face" x="-40%" y="-55%" width="180%" height="220%">
            <feDropShadow
              dx="1"
              dy="4"
              stdDeviation="3"
              floodColor="#3017a9"
              floodOpacity=".42"
            />
          </filter>
          <path
            id="big"
            d="M-130 0 Q-130 -100 -30 -100 H27 Q130 -100 130 0 Q130 99 31 99 H-14 C-38 99 -56 127 -91 131 Q-106 133 -99 117 Q-89 94 -91 82 Q-130 57 -130 0Z"
          />
          <path
            id="small"
            d="M-89 0 Q-89 -70 -17 -70 H17 Q89 -70 89 0 Q89 38 62 56 Q61 66 69 82 Q73 93 62 91 C39 89 26 70 9 70 H-17 Q-89 70 -89 0Z"
          />
          <path
            id="star"
            d="M0 -18Q2 -2 15 0Q2 2 0 18Q-2 2 -15 0Q-2 -2 0 -18Z"
            fill="currentColor"
          />
        </defs>
        <g stroke="url(#waves)" strokeWidth=".85">
          {Array.from({ length: 28 }, (_, i) => (
            <path
              key={i}
              opacity={0.25 + i * 0.012}
              d={`M-250 ${280 - i * 6} C-100 ${20 + i * 6} 20 ${106 + i * 6} 180 ${255 + i * 3} S460 ${504 - i * 7} 620 ${310 - i * 1.8} S840 ${186 + i * 6} 960 ${290 + i * 5}`}
            />
          ))}
        </g>
        <g stroke="#b2afff" opacity=".26">
          <ellipse
            cx="350"
            cy="247"
            rx="268"
            ry="130"
            transform="rotate(-23 350 247)"
          />
          <ellipse cx="350" cy="247" rx="213" ry="193" strokeDasharray="3 9" />
        </g>
        {Array.from({ length: 62 }, (_, i) => (
          <circle
            key={i}
            cx={(i * 347.7) % 690}
            cy={30 + ((i * i * 17.5) % 410)}
            r={i % 4 === 0 ? 1.9 : 1}
            fill="#b9bdff"
            opacity={0.18 + (i % 6) * 0.1}
          />
        ))}
        <circle cx="128" cy="192" r="10" fill="url(#orb)" />
        <circle cx="516" cy="112" r="12" fill="url(#light)" />
        <circle cx="553" cy="361" r="8" fill="url(#orb)" />
        <circle cx="212" cy="398" r="6" fill="url(#light)" />
        {[
          [200, 104, 1],
          [468, 155, 0.6],
          [580, 207, 0.9],
          [109, 321, 0.62],
          [357, 397, 0.8],
          [226, 82, 0.42],
          [606, 196, 0.42],
        ].map(([x, y, s]) => (
          <use
            key={x}
            href="#star"
            transform={`translate(${x} ${y}) scale(${s})`}
            color={x % 3 ? "#dfdaff" : "#92edff"}
          />
        ))}
        <g filter="url(#shadow)">
          <g transform="translate(308 215) rotate(-10)">
            <use href="#big" fill="#4432ce" y="9" />
            <use
              href="#big"
              fill="url(#violet)"
              stroke="url(#rim)"
              strokeWidth="3"
            />
            <path
              d="M-113 -11 Q-110 -86 -31 -87 H25"
              stroke="white"
              opacity=".4"
              strokeWidth="8"
              strokeLinecap="round"
              filter="url(#gloss)"
            />
            <path
              d="M-19 89 Q88 97 108 50"
              stroke="#87a5ff"
              opacity=".65"
              strokeWidth="8"
              filter="url(#gloss)"
            />
            <g filter="url(#face)" stroke="white" strokeLinecap="round">
              <path d="M-43 -25V-3M38 -25V-3" strokeWidth="21" />
              <path d="M-29 26 Q-4 53 24 26" strokeWidth="12" />
            </g>
          </g>
        </g>
        <g filter="url(#shadow)">
          <g transform="translate(450 290) rotate(12)">
            <use href="#small" fill="#2575de" y="7" />
            <use
              href="#small"
              fill="url(#blue)"
              stroke="url(#rim)"
              strokeWidth="2.5"
            />
            <path
              d="M-74 -9 Q-69 -58 -18 -59 H16"
              stroke="white"
              opacity=".54"
              strokeWidth="6"
              filter="url(#gloss)"
            />
            <g filter="url(#face)" fill="#fff">
              {[-36, 0, 36].map((x) => (
                <circle key={x} cx={x} r="11" />
              ))}
            </g>
          </g>
        </g>
      </svg>
    </div>
  );
}
