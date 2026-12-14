/**
 * Decorative laptop with an analytics dashboard, for the Reports & Analytics banner.
 * Pure artwork: the bars and the ring are shapes, not data.
 */
export function AnalyticsArt({ className }: { className?: string }) {
  const bars = [34, 48, 40, 62, 56, 74, 68, 88, 82, 104]
  return (
    <svg className={className} viewBox="0 0 330 210" preserveAspectRatio="xMaxYMax meet" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="rp-art-screen" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#14205a" />
          <stop offset="1" stopColor="#0a1036" />
        </linearGradient>
        <linearGradient id="rp-art-bar" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5fb0ff" />
          <stop offset="1" stopColor="#2c6cff" />
        </linearGradient>
        <linearGradient id="rp-art-body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#c9cfe6" />
          <stop offset="1" stopColor="#8a93b8" />
        </linearGradient>
        <radialGradient id="rp-art-shadow">
          <stop offset="0" stopColor="#000" stopOpacity="0.55" />
          <stop offset="1" stopColor="#000" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx="172" cy="200" rx="150" ry="9" fill="url(#rp-art-shadow)" />
      {/* Lid and screen */}
      <path d="M58 22 304 8l6 160-244 12Z" fill="#1b2350" stroke="#3a4680" strokeWidth="2" />
      <path d="M68 31 296 18l5 142-226 11Z" fill="url(#rp-art-screen)" />
      {/* Bars */}
      {bars.map((h, i) => {
        const x = 92 + i * 15
        const base = 150 - i * 0.55
        return <rect key={x} x={x} y={base - h} width="9" height={h} rx="2" fill="url(#rp-art-bar)" opacity={0.55 + i * 0.045} />
      })}
      {/* Trend line over the bars */}
      <path d="M96 112 126 100 156 104 186 82 216 74 246 56" fill="none" stroke="#ffd60a" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
      {/* Ring and legend dots */}
      <circle cx="270" cy="58" r="17" fill="none" stroke="#2a3474" strokeWidth="7" />
      <path d="M270 41a17 17 0 1 1-16.2 22" fill="none" stroke="#ffd60a" strokeWidth="7" strokeLinecap="round" />
      <path d="M253.8 63A17 17 0 0 1 258 46.6" fill="none" stroke="#2c6cff" strokeWidth="7" strokeLinecap="round" />
      <circle cx="262" cy="98" r="4" fill="#2fd38a" />
      <rect x="270" y="95" width="18" height="5" rx="2.5" fill="#3a4680" />
      <circle cx="262" cy="114" r="4" fill="#2fd38a" />
      <rect x="270" y="111" width="14" height="5" rx="2.5" fill="#3a4680" />
      {/* Base */}
      <path d="M40 182 312 168l14 14-12 8L52 200 34 192Z" fill="url(#rp-art-body)" />
      <path d="M150 186l64-3 2 4-64 3Z" fill="#6d769c" />
    </svg>
  )
}
