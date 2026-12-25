import { setLang, useLang, type Lang } from '@/lib/i18n'
import { cn } from '@/lib/utils'

// Each option names its own language, so it reads the same whichever language is on screen.
const OPTIONS: { lang: Lang; label: string; aria?: string }[] = [
  { lang: 'th', label: 'ไทย' },
  { lang: 'en', label: 'EN', aria: 'English' },
]

// "ไทย | EN" segmented switch. The active side uses the pink step look from the Flow stepper.
// Each button is a 44px touch target (CLAUDE.md UI rule). Global :focus-visible draws the focus ring.
export default function LangSwitch({ className }: { className?: string }) {
  const current = useLang()
  return (
    <div
      role="group"
      aria-label="ภาษา / Language"
      className={cn('inline-flex shrink-0 overflow-hidden rounded-control border border-line-2 bg-surface', className)}
    >
      {OPTIONS.map((o, i) => (
        <button
          key={o.lang}
          type="button"
          lang={o.lang}
          aria-label={o.aria}
          aria-pressed={current === o.lang}
          onClick={() => setLang(o.lang)}
          className={cn(
            'min-h-11 min-w-11 cursor-pointer px-2.5 text-[13px] leading-none font-semibold text-tx-2 transition-colors hover:bg-raised hover:text-tx',
            'aria-pressed:bg-pink-soft aria-pressed:text-pink-ink aria-pressed:shadow-[inset_0_-2px_0_var(--color-pink)] aria-pressed:hover:bg-pink-soft',
            i > 0 && 'border-l border-line-2',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}
