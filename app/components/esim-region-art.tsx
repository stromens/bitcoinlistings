/** Visuals for eSIM region tiles. Client-safe (no fs). */

const FLAG = 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/'

/** 3–4 distinctive member flags per featured region. Europe uses the EU flag; Global uses a world silhouette. */
export const REGION_COLLAGE: Record<string, string[]> = {
  asia: ['jp', 'cn', 'in', 'kr'],
  'southeast-asia': ['th', 'vn', 'id', 'sg'],
  africa: ['za', 'eg', 'ng', 'ke'],
  'north-america': ['us', 'ca', 'mx'],
  'middle-east': ['ae', 'sa', 'tr', 'il'],
  'latin-america': ['br', 'ar', 'co', 'cl'],
  'central-america': ['mx', 'gt', 'cr', 'pa'],
  caribbean: ['jm', 'cu', 'do', 'tt'],
  oceania: ['au', 'nz', 'pg', 'to'],
  balkans: ['hr', 'rs', 'gr', 'ba'],
  cis: ['ru', 'ua', 'kz', 'by'],
}

export function squareFlagUrl(url: string): string {
  return url.replace('/flags/4x3/', '/flags/1x1/')
}

function FlagImg({ src, className = '' }: { src: string; className?: string }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt=""
      width={600}
      height={600}
      loading="lazy"
      decoding="async"
      className={`h-full w-full object-cover ${className}`}
    />
  )
}

function Collage({ codes }: { codes: string[] }) {
  if (codes.length === 3) {
    const [a, b, c] = codes
    return (
      <div className="absolute inset-0 grid grid-cols-2 grid-rows-2 gap-px bg-border">
        <div className="row-span-2 overflow-hidden">
          <FlagImg src={FLAG + a + '.svg'} />
        </div>
        <div className="overflow-hidden">
          <FlagImg src={FLAG + b + '.svg'} />
        </div>
        <div className="overflow-hidden">
          <FlagImg src={FLAG + c + '.svg'} />
        </div>
      </div>
    )
  }
  return (
    <div className="absolute inset-0 grid grid-cols-2 grid-rows-2 gap-px bg-border">
      {codes.slice(0, 4).map(code => (
        <div key={code} className="overflow-hidden">
          <FlagImg src={FLAG + code + '.svg'} />
        </div>
      ))}
    </div>
  )
}

function WorldArt() {
  return (
    <div className="absolute inset-0 bg-muted" aria-hidden="true">
      <div
        className="absolute inset-0 bg-foreground/90"
        style={{
          WebkitMaskImage: 'url(/esim-art/world.svg)',
          maskImage: 'url(/esim-art/world.svg)',
          WebkitMaskSize: '100% 100%',
          maskSize: '100% 100%',
          WebkitMaskRepeat: 'no-repeat',
          maskRepeat: 'no-repeat',
        }}
      />
    </div>
  )
}

export function RegionArt({ slug }: { slug: string }) {
  const key = slug === 'european-union' ? 'europe' : slug
  if (key === 'europe' || key === 'eu') {
    return (
      <div className="absolute inset-0">
        <FlagImg src={FLAG + 'eu.svg'} />
      </div>
    )
  }
  if (key === 'global') return <WorldArt />
  const codes = REGION_COLLAGE[key]
  if (codes) return <Collage codes={codes} />
  return <div className="absolute inset-0 bg-muted" aria-hidden="true" />
}
