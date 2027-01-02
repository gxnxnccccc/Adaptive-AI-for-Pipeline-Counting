import { useId } from 'react'
import { setLang, useLang, type Lang } from '@/lib/i18n'
import { cn } from '@/lib/utils'

// Each side names its own language, so it reads the same whichever language is on screen.
const OPTIONS: { lang: Lang; label: string; aria?: string; hint: string }[] = [
  { lang: 'th', label: 'ไทย', hint: 'ใช้ภาษาไทย' },
  { lang: 'en', label: 'EN', aria: 'English', hint: 'Use English' },
]

// Round flags. Too narrow a phone (under 360px) drops them and keeps the words.
function Flag({ lang }: { lang: Lang }) {
  // Own id per copy: the shell renders two switches, and a clip inside the hidden one would not apply.
  const clip = useId()
  return (
    <svg
      viewBox="0 0 30 30"
      aria-hidden="true"
      data-flag={lang}
      className="size-[18px] shrink-0 rounded-full shadow-[0_0_0_1px_var(--color-line-2)] max-[359px]:hidden"
    >
      {lang === 'th' ? (
        <>
          <path fill="#a51931" d="M0 0h30v30H0z" />
          <path fill="#f4f5f8" d="M0 5h30v20H0z" />
          <path fill="#2d2a4a" d="M0 10h30v10H0z" />
        </>
      ) : (
        <g transform="translate(-15)">
          <clipPath id={clip}>
            <path d="M30 15h30v15zv15H0zH0V0zV0h30z" />
          </clipPath>
          <path fill="#012169" d="M0 0h60v30H0z" />
          <path stroke="#fff" strokeWidth="6" d="M0 0l60 30M60 0L0 30" />
          <path stroke="#c8102e" strokeWidth="4" clipPath={`url(#${clip})`} d="M0 0l60 30M60 0L0 30" />
          <path stroke="#fff" strokeWidth="10" d="M30 0v30M0 15h60" />
          <path stroke="#c8102e" strokeWidth="6" d="M30 0v30M0 15h60" />
        </g>
      )}
    </svg>
  )
}

// Small liquid-glass toggle (Tang 2027-01-02): both languages are always readable, a glass thumb slides to the one in
// use. Tap the language you want. It looks 34px tall; each side's ::after makes the touch target 44px.
export default function LangSwitch({ className }: { className?: string }) {
  const current = useLang()
  return (
    <div
      role="group"
      aria-label="ภาษา / Language"
      className={cn('lang-glass relative isolate inline-grid shrink-0 grid-cols-2 rounded-full p-0.5', className)}
    >
      <span
        aria-hidden="true"
        data-testid="lang-thumb"
        data-lang={current}
        className={cn('lang-thumb absolute inset-y-0.5 left-0.5 -z-10 w-[calc(50%-2px)]', current === 'en' && 'translate-x-full')}
      >
        <span key={current} className="liquid-glass" />
      </span>
      {OPTIONS.map((o) => (
        <button
          key={o.lang}
          type="button"
          lang={o.lang}
          aria-label={o.aria}
          aria-pressed={current === o.lang}
          title={o.hint}
          onClick={() => setLang(o.lang)}
          className="relative inline-flex h-[30px] min-w-11 cursor-pointer items-center justify-center gap-1.5 rounded-full px-2.5 text-[13px] leading-none font-semibold text-tx-2 transition-colors after:absolute after:inset-x-0 after:-inset-y-[7px] hover:text-tx aria-pressed:font-bold aria-pressed:text-accent min-[360px]:pr-3 min-[360px]:pl-2"
        >
          <Flag lang={o.lang} />
          {o.label}
        </button>
      ))}
    </div>
  )
}
