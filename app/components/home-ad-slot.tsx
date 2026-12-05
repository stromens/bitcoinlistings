/** Homepage ad slot: bitcoin-orange gradient panel with an illustrated motif
 *  (billboard with a bitcoin coin + lightning, small storefront, coins). Opens a mailto to NEXT_PUBLIC_AD_CONTACT_EMAIL.
 *  Text is only the "Ad" label, "Want your ad here?" and a "Contact us" button. */
export function HomeAdSlot({ title = "Want your ad here?", cta = "Contact us", adLabel = "Ad" }: { title?: string; cta?: string; adLabel?: string }) {
  return (
    <a
      href={`mailto:${process.env.NEXT_PUBLIC_AD_CONTACT_EMAIL || ""}?subject=Ad%20on%20bitcoinlistings.org`}
      aria-label={`${title} ${cta}`}
      className="group relative isolate mt-2 flex min-h-[132px] items-center overflow-hidden rounded-3xl bg-[#1c1108] text-white shadow-[0_18px_40px_-24px_rgba(120,53,0,0.6)] ring-1 ring-black/5 sm:mt-4 sm:min-h-[168px]"
    >
      {/* Gradient + pattern */}
      <div aria-hidden className="absolute inset-0 -z-10 bg-[linear-gradient(105deg,#1d120a_0%,#4a2408_30%,#c25a06_68%,#f7931a_100%)]" />
      <svg aria-hidden className="absolute inset-0 -z-10 h-full w-full opacity-[0.13]" preserveAspectRatio="none">
        <defs>
          <pattern id="ad-dots" width="22" height="22" patternUnits="userSpaceOnUse">
            <circle cx="2" cy="2" r="1.4" fill="#fff" />
          </pattern>
        </defs>
        <rect width="100%" height="100%" fill="url(#ad-dots)" />
      </svg>
      <div aria-hidden className="absolute -right-16 -top-24 -z-10 h-72 w-72 rounded-full bg-[#ffb347]/40 blur-3xl" />
      <div aria-hidden className="absolute -left-20 -bottom-28 -z-10 h-64 w-64 rounded-full bg-[#f7931a]/25 blur-3xl" />

      {/* Copy */}
      <div className="relative z-10 flex w-[52%] flex-col items-start gap-2.5 px-5 py-5 sm:w-auto sm:gap-4 sm:px-10 sm:py-7">
        <span className="rounded-full border border-white/35 bg-white/10 px-2 py-px text-[10px] font-semibold uppercase tracking-[0.16em] text-white/90 backdrop-blur-sm">{adLabel}</span>
        <span className="text-balance text-[22px] font-bold leading-tight tracking-tight sm:text-4xl">{title}</span>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-white px-4 py-2 text-sm font-semibold text-[#1c1108] shadow-[0_6px_16px_-8px_rgba(0,0,0,0.5)] transition group-hover:-translate-y-px group-hover:bg-[#fff7ec] sm:px-5 sm:py-2.5 sm:text-[15px]">
          {cta}
          <svg aria-hidden viewBox="0 0 20 20" className="h-4 w-4 transition-transform group-hover:translate-x-0.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 10h12M11 5l5 5-5 5" /></svg>
        </span>
      </div>

      {/* Illustration: billboard with bitcoin coin + lightning, storefront, coins */}
      <svg
        aria-hidden
        viewBox="0 0 420 200"
        className="pointer-events-none absolute right-1 top-1/2 z-0 hidden -translate-y-1/2 sm:right-6 sm:block sm:w-[400px]"
      >
        <defs>
          <linearGradient id="ad-board" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ffffff" stopOpacity="0.98" />
            <stop offset="1" stopColor="#fff1dc" stopOpacity="0.95" />
          </linearGradient>
          <linearGradient id="ad-coin" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ffd27a" />
            <stop offset="1" stopColor="#f08a0c" />
          </linearGradient>
          <linearGradient id="ad-awning" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#fff7ec" />
            <stop offset="1" stopColor="#ffe2bd" />
          </linearGradient>
        </defs>

        {/* soft glow behind billboard */}
        <circle cx="262" cy="92" r="86" fill="#fff" opacity="0.10" />

        {/* Billboard frame + posts */}
        <rect x="236" y="150" width="9" height="44" rx="3" fill="#2a1a0c" opacity="0.75" />
        <rect x="330" y="150" width="9" height="44" rx="3" fill="#2a1a0c" opacity="0.75" />
        <rect x="170" y="22" width="236" height="136" rx="16" fill="#2a1a0c" opacity="0.22" transform="translate(6 8)" />
        <rect x="170" y="22" width="236" height="136" rx="16" fill="url(#ad-board)" />
        <rect x="182" y="34" width="212" height="112" rx="10" fill="none" stroke="#f7931a" strokeOpacity="0.35" strokeWidth="2" strokeDasharray="6 6" />

        {/* Bitcoin coin on the billboard */}
        <circle cx="246" cy="90" r="42" fill="url(#ad-coin)" />
        <circle cx="246" cy="90" r="35" fill="none" stroke="#fff" strokeOpacity="0.55" strokeWidth="2.5" />
        <text x="246" y="105" textAnchor="middle" fontFamily="Arial, Helvetica, sans-serif" fontWeight="700" fontSize="46" fill="#fff">₿</text>

        {/* Lightning bolt badge */}
        <g transform="translate(316 56)">
          <circle cx="28" cy="34" r="30" fill="#1c1108" />
          <path d="M33 10 L14 38 h13 l-5 22 22-30 H31 z" fill="#fbbf24" />
        </g>

        {/* Storefront */}
        <g transform="translate(40 92)">
          <rect x="0" y="26" width="112" height="74" rx="6" fill="#fff7ec" />
          <rect x="14" y="46" width="34" height="30" rx="4" fill="#f7931a" opacity="0.85" />
          <rect x="60" y="46" width="38" height="54" rx="4" fill="#3a2312" />
          <circle cx="90" cy="74" r="2.5" fill="#ffd27a" />
          {/* awning */}
          <path d="M-6 28 L6 0 H106 L118 28 Z" fill="url(#ad-awning)" />
          <path d="M-6 28 q7 12 14 0 q7 12 14 0 q7 12 14 0 q7 12 14 0 q7 12 14 0 q7 12 14 0 q7 12 14 0 q7 12 14 0 q7 12 14 0" fill="#f7931a" />
          <path d="M8 0 L0 28" stroke="#f4b46a" strokeWidth="0" />
        </g>

        {/* Coin stack */}
        <g transform="translate(150 150)">
          <ellipse cx="22" cy="36" rx="22" ry="8" fill="#b9620a" />
          <rect x="0" y="26" width="44" height="10" fill="#e07d0b" />
          <ellipse cx="22" cy="26" rx="22" ry="8" fill="#ffc266" />
          <rect x="0" y="14" width="44" height="10" fill="#e8890f" />
          <ellipse cx="22" cy="14" rx="22" ry="8" fill="#ffd27a" />
          <rect x="0" y="2" width="44" height="10" fill="#f0961a" />
          <ellipse cx="22" cy="2" rx="22" ry="8" fill="#ffe0a3" />
        </g>

        {/* sparkles */}
        <path d="M150 40 l3 8 8 3-8 3-3 8-3-8-8-3 8-3z" fill="#fff" opacity="0.85" />
        <path d="M398 150 l2 6 6 2-6 2-2 6-2-6-6-2 6-2z" fill="#fff" opacity="0.7" />
        <circle cx="140" cy="120" r="3" fill="#fff" opacity="0.6" />
      </svg>
    
      {/* Mobile illustration: billboard with bitcoin coin + lightning badge */}
      <svg
        aria-hidden
        viewBox="160 10 250 184"
        className="pointer-events-none absolute right-3 top-1/2 z-0 w-[168px] -translate-y-1/2 sm:hidden"
      >
        <defs>
          <linearGradient id="ad-board-m" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ffffff" stopOpacity="0.98" />
            <stop offset="1" stopColor="#fff1dc" stopOpacity="0.95" />
          </linearGradient>
          <linearGradient id="ad-coin-m" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#ffd27a" />
            <stop offset="1" stopColor="#f08a0c" />
          </linearGradient>
        </defs>
        <circle cx="286" cy="96" r="88" fill="#fff" opacity="0.10" />
        <rect x="236" y="150" width="9" height="44" rx="3" fill="#2a1a0c" opacity="0.75" />
        <rect x="330" y="150" width="9" height="44" rx="3" fill="#2a1a0c" opacity="0.75" />
        <rect x="170" y="22" width="236" height="136" rx="16" fill="#2a1a0c" opacity="0.22" transform="translate(6 8)" />
        <rect x="170" y="22" width="236" height="136" rx="16" fill="url(#ad-board-m)" />
        <rect x="182" y="34" width="212" height="112" rx="10" fill="none" stroke="#f7931a" strokeOpacity="0.35" strokeWidth="2" strokeDasharray="6 6" />
        <circle cx="240" cy="90" r="42" fill="url(#ad-coin-m)" />
        <circle cx="240" cy="90" r="35" fill="none" stroke="#fff" strokeOpacity="0.55" strokeWidth="2.5" />
        <text x="240" y="105" textAnchor="middle" fontFamily="Arial, Helvetica, sans-serif" fontWeight="700" fontSize="46" fill="#fff">₿</text>
        <g transform="translate(318 56)">
          <circle cx="28" cy="34" r="30" fill="#1c1108" />
          <path d="M33 10 L14 38 h13 l-5 22 22-30 H31 z" fill="#fbbf24" />
        </g>
        <path d="M150 40 l3 8 8 3-8 3-3 8-3-8-8-3 8-3z" fill="#fff" opacity="0.85" />
      </svg>
    </a>
  )
}
