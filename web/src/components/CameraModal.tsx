import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { CameraOff, Images, RefreshCw, ShieldCheck, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { bi, t, tx, type Pair } from '@/lib/i18n'
import { cn } from '@/lib/utils'

// asking -> live | denied (NotAllowedError) | none (NotFoundError, other errors, or no mediaDevices)
type CamState = 'asking' | 'live' | 'denied' | 'none'

type Props = {
  onShots: (files: File[]) => void // Done with at least 1 shot; the parent closes the modal
  onClose: () => void // X, Esc, or Done with 0 shots (shots taken so far are dropped, as in the preview)
  onPickInstead: () => void // denied / no camera: close and open the normal photo picker
}

// Plain http on a phone has no navigator.mediaDevices (secure context only).
export const canUseLiveCamera = () => typeof navigator !== 'undefined' && !!navigator.mediaDevices?.getUserMedia

const JPEG_QUALITY = 0.92
// Without a size the browser may give only 640x480, far too small for big loads (docs/problem-log.md 2027-01-02).
// 4:3 like phone sensors; the upload is shrunk later (compress.ts). Ideal only, no min/exact: a small webcam still opens.
// Asked on the open track, not in getUserMedia: there the size competes with facingMode and can pick another lens or the front camera.
const SIZE = { width: { ideal: 4096 }, height: { ideal: 3072 } }
const SIZE_WAIT_MS = 2000
const stopAll = (s: MediaStream | null) => s?.getTracks().forEach((tr) => tr.stop())

// Best effort: refused, not supported or too slow = the camera keeps its default size. Never throws, never hangs.
async function askLargeSize(s: MediaStream) {
  let timer: number | undefined
  const tooSlow = new Promise((res) => (timer = window.setTimeout(res, SIZE_WAIT_MS)))
  try {
    await Promise.race([s.getVideoTracks()[0]?.applyConstraints?.(SIZE), tooSlow])
  } catch {
    // default size
  } finally {
    window.clearTimeout(timer)
  }
}

// Small grey caption ("No photos yet"). Not a translation line.
const Muted = ({ children }: { children: ReactNode }) => (
  <span className="text-[12.5px] font-normal tracking-[.01em] text-tx-3">{children}</span>
)

function Message({ icon, tone, title, hint, role }: { icon: ReactNode; tone: string; title: Pair; hint: Pair; role: 'status' | 'alert' }) {
  return (
    <div
      role={role}
      className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-raised p-6 text-center"
    >
      <span className={cn('mb-1.5 grid size-16 place-items-center rounded-full', tone)}>{icon}</span>
      <h3 className="text-lg font-semibold">{tx(title)}</h3>
      <p className="max-w-[380px] text-sm text-tx-2">{tx(hint)}</p>
      {role === 'status' && (
        <span aria-hidden="true" className="mt-1.5 size-[22px] rounded-full border-2 border-accent/30 border-t-accent motion-safe:animate-spin" />
      )}
    </div>
  )
}

export default function CameraModal({ onShots, onClose, onPickInstead }: Props) {
  const [state, setState] = useState<CamState>(() => (canUseLiveCamera() ? 'asking' : 'none'))
  const [attempt, setAttempt] = useState(0)
  const [shots, setShots] = useState<File[]>([])
  const [thumb, setThumb] = useState<string | null>(null)
  const [flash, setFlash] = useState(0)
  // A shot is being exported (a large one takes a moment). The ref stops a second tap in the same tick, the state is for the UI.
  const [busy, setBusy] = useState(false)
  const busyRef = useRef(false)
  const closedRef = useRef(false)

  const dialogRef = useRef<HTMLDivElement>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const shutterRef = useRef<HTMLButtonElement>(null)
  const videoRef = useRef<HTMLVideoElement>(null)
  const thumbRef = useRef<string | null>(null)

  // Open the stream; every exit path (close, Done, unmount, route change) runs the cleanup and stops the tracks.
  useEffect(() => {
    if (!canUseLiveCamera()) return
    let cancelled = false
    let stream: MediaStream | null = null // always the newest one
    const listeners = new AbortController()

    async function open(askSize: boolean) {
      let s: MediaStream
      try {
        s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' }, audio: false })
      } catch (e) {
        if (cancelled) return
        const name = e instanceof Error || e instanceof DOMException ? e.name : ''
        setState(name === 'NotAllowedError' || name === 'SecurityError' ? 'denied' : 'none')
        return
      }
      if (cancelled) return stopAll(s) // closed while the browser prompt was open
      stream = s
      if (askSize) await askLargeSize(s) // before attaching, so the video never shows (or shoots) a small first frame
      if (cancelled) return // closed meanwhile: the cleanup has stopped the tracks

      const v = videoRef.current
      const track = s.getVideoTracks()[0]
      // The browser ended the track. Chromium does that when the restart at the new size fails, sometimes late:
      // open once more without a size. That one ending too = no camera, so this never loops.
      const lost = () => {
        stopAll(s)
        if (v) v.srcObject = null
        setState(askSize ? 'asking' : 'none')
        if (askSize) void open(false)
      }
      if (track?.readyState === 'ended') return lost()
      track?.addEventListener('ended', lost, { once: true, signal: listeners.signal }) // our own stop() fires no event
      if (v) {
        v.srcObject = s
        v.play?.()?.catch(() => {}) // autoPlay covers it; play() can reject if interrupted
      }
      setState('live')
    }
    void open(true)
    return () => {
      cancelled = true
      listeners.abort()
      stopAll(stream)
    }
  }, [attempt])

  // Focus goes back to whatever opened the modal (the Open camera button).
  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null
    closedRef.current = false // StrictMode runs the cleanup once, then this again
    return () => {
      closedRef.current = true
      opener?.focus?.()
      if (thumbRef.current) URL.revokeObjectURL(thumbRef.current)
    }
  }, [])

  // Same as the preview: shutter when live, otherwise the close button.
  useEffect(() => {
    ;(state === 'live' ? shutterRef : closeRef).current?.focus()
  }, [state])

  function onKeyDown(e: KeyboardEvent) {
    if (e.key === 'Escape') {
      e.stopPropagation()
      onClose()
      return
    }
    if (e.key !== 'Tab' || !dialogRef.current) return
    // Focus trap: wrap Tab / Shift+Tab inside the dialog.
    const items = Array.from(dialogRef.current.querySelectorAll<HTMLElement>('button:not([disabled])'))
    if (items.length === 0) return
    const first = items[0]
    const last = items[items.length - 1]
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault()
      last.focus()
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault()
      first.focus()
    }
  }

  async function capture() {
    const v = videoRef.current
    if (busyRef.current || !v || !v.videoWidth || !v.videoHeight) return // still exporting, or no frame yet
    // Camera lost: the video can still show its last frame, which would be a stale shot.
    if ((v.srcObject as MediaStream | null)?.getVideoTracks()[0]?.readyState !== 'live') return
    busyRef.current = true
    setBusy(true)
    const canvas = document.createElement('canvas')
    try {
      canvas.width = v.videoWidth
      canvas.height = v.videoHeight
      const ctx = canvas.getContext('2d')
      if (!ctx) return // no blank shot
      ctx.drawImage(v, 0, 0, canvas.width, canvas.height)
      const blob = await new Promise<Blob | null>((res) => canvas.toBlob(res, 'image/jpeg', JPEG_QUALITY))
      if (!blob || closedRef.current) return // closed meanwhile: a thumbnail URL made now would never be revoked
      const file = new File([blob], `camera-${Date.now()}.jpg`, { type: 'image/jpeg' })
      if (thumbRef.current) URL.revokeObjectURL(thumbRef.current)
      thumbRef.current = URL.createObjectURL(file)
      setThumb(thumbRef.current)
      setShots((prev) => [...prev, file])
      setFlash((n) => n + 1)
    } catch {
      // Could not draw or export: no shot, same as a null blob.
    } finally {
      canvas.width = canvas.height = 0 // free the pixels now, as in compress.ts: a shot can be about 12 MP
      busyRef.current = false
      setBusy(false)
    }
  }

  // `busy` too, not only the ref: it changes in the same render as `shots`, so Done never sees the list without the new shot.
  const done = () => {
    if (busy || busyRef.current) return
    if (shots.length) onShots(shots)
    else onClose()
  }
  // The camera can be lost after some shots: hand those over first, this button must not drop them.
  const pickInstead = () => {
    if (busy || busyRef.current) return
    if (shots.length) onShots(shots)
    onPickInstead()
  }
  const doneBtn = (
    <Button
      variant="secondary"
      className="justify-self-end aria-disabled:cursor-not-allowed aria-disabled:opacity-45"
      aria-disabled={busy || undefined}
      onClick={done}
    >
      <span>{tx(t.camDone)}</span>
    </Button>
  )
  const retry = () => {
    setState('asking')
    setAttempt((n) => n + 1)
  }
  const taken = t.camTaken(shots.length)

  return createPortal(
    <div className="fixed inset-0 z-[100] grid place-items-center bg-tx/40 p-4 backdrop-blur-sm max-sm:p-0">
      {/* Intro (Tang 2026-11-24): a camera rises from the bottom, flashes, then the live view appears.
          CSS only and pointer-events none, so the dialog underneath works the whole time (the stream starts at once). */}
      <div aria-hidden="true" data-testid="cam-intro" className="cam-intro">
        <svg viewBox="0 0 160 120" className="cam-intro-body">
          <rect x="52" y="10" width="40" height="18" rx="5" fill="#062466" />
          <rect x="112" y="16" width="22" height="12" rx="3" fill="#fd91cc" />
          <rect x="8" y="24" width="144" height="90" rx="16" fill="#09318d" />
          <rect x="8" y="24" width="144" height="18" rx="9" fill="#ffffff" opacity=".12" />
          <circle cx="80" cy="70" r="34" fill="#ffffff" />
          <circle cx="80" cy="70" r="27" fill="#0a1a4a" />
          <circle cx="80" cy="70" r="17" fill="#1d3f9a" />
          <circle cx="72" cy="62" r="6" fill="#ffffff" opacity=".85" />
          <circle cx="132" cy="44" r="5" fill="#fd91cc" />
        </svg>
        <span className="cam-intro-flash" />
      </div>
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="cam-title"
        data-cam={state}
        onKeyDown={onKeyDown}
        className="cam-dialog flex w-full max-w-[min(760px,calc((100dvh_-_230px)_*_1.333))] flex-col rounded-card border border-line bg-surface shadow-pop max-sm:h-full max-sm:max-w-none max-sm:rounded-none max-sm:border-0"
      >
        <div className="flex items-start gap-3 px-[18px] pt-[18px] max-sm:px-3 max-sm:pt-3">
          <h2 id="cam-title" className="text-lg leading-tight font-bold">
            {tx(t.camTitle)}
          </h2>
          <Button ref={closeRef} variant="ghost" size="icon" className="ml-auto" aria-label={bi(t.camClose)} onClick={onClose}>
            <X aria-hidden="true" className="size-5" />
          </Button>
        </div>

        <div className="relative mx-[18px] mt-3 aspect-4/3 overflow-hidden rounded-control border border-line bg-black max-sm:mx-2 max-sm:mt-2 max-sm:aspect-auto max-sm:flex-1">
          {/* Always mounted so the stream can attach as soon as it arrives. */}
          <video
            ref={videoRef}
            data-testid="cam-video"
            autoPlay
            playsInline
            muted
            aria-hidden="true"
            className={cn('absolute inset-0 size-full object-cover', state !== 'live' && 'invisible')}
          />
          {state === 'live' && (
            <>
              <div aria-hidden="true" className="pointer-events-none absolute inset-x-[7%] inset-y-[9%]">
                <i className="absolute top-0 left-0 size-7 border-t-3 border-l-3 border-accent" />
                <i className="absolute top-0 right-0 size-7 border-t-3 border-r-3 border-accent" />
                <i className="absolute bottom-0 left-0 size-7 border-b-3 border-l-3 border-accent" />
                <i className="absolute right-0 bottom-0 size-7 border-r-3 border-b-3 border-accent" />
              </div>
              <span className="absolute top-2.5 left-2.5 inline-flex min-h-[30px] items-center gap-1.5 rounded-full border border-ok/40 bg-surface/90 px-2.5 py-0.5 text-[13px] font-semibold text-ok">
                <span aria-hidden="true" className="size-2 rounded-full bg-current motion-safe:animate-api-pulse" />
                <span>{tx(t.camLive)}</span>
              </span>
              <span className="absolute bottom-3 left-1/2 max-w-[92%] -translate-x-1/2 rounded-full border border-line bg-bg/85 px-3 py-1.5 text-center text-[13px]">
                {tx(t.camHint)}
              </span>
              {/* White flash per shot; no flash under reduced motion. */}
              {flash > 0 && (
                <div
                  key={flash}
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0 bg-white opacity-0 duration-350 ease-out motion-safe:animate-in motion-safe:fade-in-85"
                />
              )}
            </>
          )}
          {state === 'asking' && (
            <Message
              role="status"
              tone="bg-accent/12 text-accent"
              icon={<ShieldCheck aria-hidden="true" className="size-8" />}
              title={t.camAsking}
              hint={t.camAskingHint}
            />
          )}
          {state === 'denied' && (
            <Message
              role="alert"
              tone="bg-err/12 text-err"
              icon={<CameraOff aria-hidden="true" className="size-8" />}
              title={t.camDenied}
              hint={t.camDeniedHint}
            />
          )}
          {state === 'none' && (
            <Message
              role="alert"
              tone="bg-raised text-tx-2"
              icon={<CameraOff aria-hidden="true" className="size-8" />}
              title={t.camNone}
              hint={t.camNoneHint}
            />
          )}
        </div>

        {state === 'live' && (
          <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-3 px-[18px] pt-3.5 pb-[18px] max-sm:px-3 max-sm:pb-[calc(14px+env(safe-area-inset-bottom))]">
            <div data-testid="cam-taken" aria-live="polite" className="flex min-w-0 items-center gap-2 text-sm">
              {shots.length > 0 ? (
                <>
                  {thumb && <img src={thumb} alt="" className="h-[33px] w-11 shrink-0 rounded-md border border-line-2 object-cover" />}
                  <span className="leading-tight">{tx(taken)}</span>
                </>
              ) : (
                <Muted>{tx(t.camNoneYet)}</Muted>
              )}
            </div>
            <button
              ref={shutterRef}
              type="button"
              aria-label={bi(t.camCapture)}
              // aria-disabled, not disabled: a disabled button drops the focus and leaves the focus trap.
              aria-disabled={busy || undefined}
              onClick={capture}
              className="group grid size-[72px] cursor-pointer place-items-center rounded-full border-4 border-tx bg-transparent p-0 aria-disabled:cursor-not-allowed aria-disabled:opacity-45"
            >
              <span
                aria-hidden="true"
                className="size-[54px] rounded-full bg-tx transition-transform duration-100 group-active:scale-90 motion-reduce:transition-none"
              />
            </button>
            {doneBtn}
          </div>
        )}

        {(state === 'denied' || state === 'none') && (
          <div className="flex flex-wrap justify-end gap-2 px-[18px] pt-2 pb-[18px] max-sm:px-3 max-sm:pb-[calc(14px+env(safe-area-inset-bottom))]">
            {state === 'denied' && (
              <Button variant="secondary" onClick={retry}>
                <RefreshCw aria-hidden="true" className="size-5" />
                <span>{tx(t.tryAgain)}</span>
              </Button>
            )}
            {shots.length > 0 && doneBtn}
            <Button
              className="aria-disabled:cursor-not-allowed aria-disabled:opacity-45"
              aria-disabled={busy || undefined}
              onClick={pickInstead}
            >
              <Images aria-hidden="true" className="size-5" />
              <span>{tx(t.camPickInstead)}</span>
            </Button>
          </div>
        )}
      </div>
    </div>,
    document.body,
  )
}
