export function BetaPill({ className = '' }: { className?: string }) {
  return (
    <span
      data-bl="beta-pill"
      className={`inline-flex shrink-0 items-center rounded-full bg-foreground px-1.5 py-px text-[10px] font-semibold leading-4 tracking-wide text-background ${className}`}
    >
      Beta
    </span>
  )
}
