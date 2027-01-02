// Decoration inside the login button (Tang 2027-01-02), all in index.css (.wave-btn): hidden at rest, so the button is
// plain; on hover / focus / press the sea rises, a cartoon tsunami curls up on both sides and blobs drift over the
// label. Our own drawing, all aria-hidden.

// Foam = overlapping circles that the #foam-goo filter melts into one blobby edge. [cx, cy, r]
const FOAM = [
  [10, 36, 4], [17, 29, 5], [25, 21, 5.5], [34, 14, 6], [45, 9.5, 6.5], [57, 7.5, 6.5], [69, 7, 6.5], [81, 9, 6.5], [92, 14, 6], [100, 21, 5.2], [104, 29, 4],
  [103, 35, 2.4], [88, 21, 3.4], [76, 17, 4], [64, 17, 3.2], [51, 20, 3.6], [39, 25, 3], [29, 32, 2.8],
]
// Droplets that always hang off the foam tip. [cx, cy, r]
const DROPS = [
  [112, 17, 3.4], [119, 27, 2.6], [111, 41, 2.8],
]
// Blobs over the label: x in % of the button, y and size in px (they end above the label, 22px down), blue = tinted.
const SPRAY: { x: number; y: number; size: number; blue?: boolean }[] = [
  { x: 36, y: 6, size: 13 }, { x: 41.5, y: 2, size: 8, blue: true }, { x: 46, y: 9, size: 10 }, { x: 53, y: 3, size: 14 },
  { x: 59.5, y: 11, size: 7, blue: true }, { x: 64, y: 4, size: 10 }, { x: 70, y: 7, size: 12 }, { x: 75.5, y: 3, size: 7 },
]

function Curl({ className }: { className: string }) {
  return (
    <svg viewBox="0 0 130 64" className={className}>
      <path className="wave-body" d="M-4 68V44C12 34 26 12 54 8c26-4 48 4 51 23-9-11-26-11-31 1-5 13 9 28 42 36z" />
      <path className="wave-shade" d="M105 31C92 13 70 14 65 31c-4 15 9 30 35 37h16C83 60 69 45 74 32c5-12 22-12 31-1z" />
      <path className="wave-line" d="M10 64c2-16 12-32 28-40M24 64c0-14 6-26 17-33M39 64c-3-10-1-19 5-26M54 64c-5-8-7-16-4-24" />
      <g filter="url(#foam-goo)" className="wave-foam">
        {FOAM.map(([cx, cy, r]) => (
          <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} />
        ))}
        {DROPS.map(([cx, cy, r]) => (
          <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} />
        ))}
      </g>
    </svg>
  )
}

export default function WaveDecor() {
  return (
    <span aria-hidden="true" data-testid="wave-decor" className="wave-sea">
      <Curl className="wave-curl wave-curl-left" />
      <Curl className="wave-curl wave-curl-right" />
      <span className="wave-spray">
        {SPRAY.map((b, i) => (
          <i
            key={b.x}
            className={b.blue ? 'wave-blob-blue' : undefined}
            style={{ ['--x' as string]: b.x, top: b.y, width: b.size, height: b.size, ['--wait' as string]: `${300 + i * 45}ms` }}
          />
        ))}
      </span>
      <span className="wave-swell wave-swell-back" />
      <span className="wave-swell wave-swell-front" />
      <svg width="0" height="0" className="absolute">
        <filter id="foam-goo" x="-10%" y="-20%" width="130%" height="150%">
          <feGaussianBlur in="SourceGraphic" stdDeviation="1.5" result="blur" />
          <feColorMatrix in="blur" values="1 0 0 0 0  0 1 0 0 0  0 0 1 0 0  0 0 0 20 -7" />
        </filter>
      </svg>
    </span>
  )
}
