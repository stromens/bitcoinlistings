/** Server-rendered shop icon. Failed loads fall back via the data-fb / data-letter listener in SiteShell. */
function shopLetter(name?: string): string {
  const t = (name || '').trim()
  const m = t.match(/[\p{L}\p{N}]/u)
  return (m ? m[0] : t.charAt(0)).toUpperCase()
}

function LetterFallback({ letter, size, className }: { letter: string; size: number; className: string }) {
  return (
    <span
      aria-hidden="true"
      className={`flex-shrink-0 ${className}`}
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        justifyContent: 'center',
        width: size,
        height: size,
        borderRadius: 4,
        background: '#e7e5e4',
        color: '#44403c',
        fontWeight: 600,
        fontSize: Math.max(9, Math.round(size * 0.45)),
        lineHeight: 1,
        userSelect: 'none',
      }}
    >
      {letter}
    </span>
  )
}

export function StaticShopIcon({
  fav,
  size = 16,
  className = '',
  lazy = true,
  name,
}: {
  fav?: string
  size?: number
  className?: string
  lazy?: boolean
  name?: string
}) {
  const letter = shopLetter(name)
  if (!fav) {
    return letter ? <LetterFallback letter={letter} size={size} className={className} /> : (
      // eslint-disable-next-line @next/next/no-img-element
      <img
        src="/favicon.svg"
        alt=""
        width={size}
        height={size}
        style={{ width: size, height: size }}
        className={`flex-shrink-0 rounded-[4px] object-contain ${className}`}
      />
    )
  }
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={fav}
      alt=""
      width={size}
      height={size}
      loading={lazy ? 'lazy' : 'eager'}
      decoding="async"
      referrerPolicy="no-referrer"
      data-letter={letter || undefined}
      style={{ width: size, height: size, backgroundColor: '#f4f4f5' }}
      className={`flex-shrink-0 rounded-[4px] object-contain ${className}`}
    />
  )
}
