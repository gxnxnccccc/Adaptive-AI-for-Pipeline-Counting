import { StrictMode } from 'react'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { setLang } from '@/lib/i18n'
import CameraModal from './CameraModal'

// jsdom has no getUserMedia, no video frames and no canvas: all faked here.
// Like a real track: stop() ends it without an event; die() is the browser ending it (unplugged, failed restart), with one.
class FakeTrack extends EventTarget {
  readyState: 'live' | 'ended' = 'live'
  stop = vi.fn(() => void (this.readyState = 'ended'))
  applyConstraints: (() => Promise<void>) | undefined
  constructor(apply?: (track: FakeTrack) => Promise<void>) {
    super()
    this.applyConstraints = apply && vi.fn(() => apply(this))
  }
  die() {
    this.readyState = 'ended'
    this.dispatchEvent(new Event('ended'))
  }
}
function fakeStream(apply: ((track: FakeTrack) => Promise<void>) | undefined = () => Promise.resolve()) {
  const track = new FakeTrack(apply)
  return { stream: { getTracks: () => [track], getVideoTracks: () => [track] } as unknown as MediaStream, track }
}
function mockMedia(getUserMedia: () => Promise<MediaStream>) {
  const fn = vi.fn(getUserMedia)
  Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: fn } })
  return fn
}
const domErr = (name: string) => new DOMException('camera', name)

function setup(props: Partial<Parameters<typeof CameraModal>[0]> = {}) {
  const onShots = vi.fn()
  const onClose = vi.fn()
  const onPickInstead = vi.fn()
  const user = userEvent.setup()
  const view = render(<CameraModal onShots={onShots} onClose={onClose} onPickInstead={onPickInstead} {...props} />)
  return { user, onShots, onClose, onPickInstead, ...view }
}
const shutter = () => screen.findByRole('button', { name: /Capture/ })

beforeEach(() => {
  setLang('en') // this file queries English only
  let n = 0
  URL.createObjectURL = vi.fn(() => `blob:cam-${n++}`)
  URL.revokeObjectURL = vi.fn()
  vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
  Object.defineProperty(HTMLVideoElement.prototype, 'videoWidth', { configurable: true, get: () => 1280 })
  Object.defineProperty(HTMLVideoElement.prototype, 'videoHeight', { configurable: true, get: () => 960 })
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ drawImage: vi.fn() } as never)
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (cb, type) {
    cb(new Blob(['jpg'], { type }))
  })
})

afterEach(() => {
  vi.restoreAllMocks()
  Reflect.deleteProperty(navigator, 'mediaDevices')
  Reflect.deleteProperty(HTMLVideoElement.prototype, 'videoWidth')
  Reflect.deleteProperty(HTMLVideoElement.prototype, 'videoHeight')
})

describe('CameraModal', () => {
  it('is a labelled modal dialog: asking, then live with the rear camera', async () => {
    let resolve!: (s: MediaStream) => void
    const gum = mockMedia(() => new Promise((r) => (resolve = r)))
    setup()
    const dialog = screen.getByRole('dialog', { name: /Camera/ })
    expect(dialog).toHaveAttribute('aria-modal', 'true')
    expect(screen.getByRole('status')).toHaveTextContent('Asking for camera permission')
    // No size here: it would compete with facingMode when the browser picks the camera.
    expect(gum).toHaveBeenCalledWith({ video: { facingMode: 'environment' }, audio: false })

    await act(async () => resolve(fakeStream().stream))
    expect(await shutter()).toHaveFocus()
    expect(dialog).toHaveAttribute('data-cam', 'live')
    expect(screen.getByText('Live')).toBeInTheDocument()
  })

  describe('large size, asked on the chosen camera', () => {
    const cam = () => screen.getByRole('dialog', { name: /Camera/ }).getAttribute('data-cam')
    const srcObject = () => (screen.getByTestId('cam-video') as HTMLVideoElement).srcObject

    it('asks for an ideal size (no min / exact) and goes live only once it is applied', async () => {
      let applied!: () => void
      const { stream, track } = fakeStream(() => new Promise((r) => (applied = r)))
      mockMedia(() => Promise.resolve(stream))
      setup()
      await waitFor(() => expect(track.applyConstraints).toHaveBeenCalledOnce())
      expect(track.applyConstraints).toHaveBeenCalledWith({ width: { ideal: 4096 }, height: { ideal: 3072 } })
      expect(cam()).toBe('asking')
      expect(srcObject()).toBeFalsy() // attached after, so the video never has a small first frame
      await act(async () => applied())
      expect(cam()).toBe('live')
      expect(srcObject()).toBe(stream)
    })

    it.each([
      ['is rejected', () => fakeStream(() => Promise.reject(new DOMException('x', 'OverconstrainedError'))).stream],
      ['throws', () => fakeStream(() => { throw new TypeError('x') }).stream],
      ['is missing', () => {
        const { stream, track } = fakeStream()
        track.applyConstraints = undefined
        return stream
      }],
      ['has no video track', () => ({ getTracks: () => [], getVideoTracks: () => [] }) as unknown as MediaStream],
    ])('still goes live at the default size when applyConstraints %s', async (_, stream) => {
      mockMedia(() => Promise.resolve(stream()))
      setup()
      expect(await shutter()).toBeInTheDocument()
    })

    describe('when it never settles', () => {
      beforeEach(() => void vi.useFakeTimers())
      afterEach(() => void vi.useRealTimers())
      const pass = (ms: number) => act(async () => void (await vi.advanceTimersByTimeAsync(ms)))

      it('goes live anyway after 2 s', async () => {
        mockMedia(() => Promise.resolve(fakeStream(() => new Promise(() => {})).stream))
        setup()
        await pass(1900)
        expect(cam()).toBe('asking')
        await pass(200)
        expect(cam()).toBe('live')
      })

      it('closing meanwhile stops the track and never attaches the stream', async () => {
        const { stream, track } = fakeStream(() => new Promise(() => {}))
        mockMedia(() => Promise.resolve(stream))
        const { unmount } = setup()
        await pass(100)
        const video = screen.getByTestId('cam-video') as HTMLVideoElement
        expect(track.stop).not.toHaveBeenCalled()
        unmount()
        expect(track.stop).toHaveBeenCalledOnce()
        await pass(3000)
        expect(video.srcObject).toBeFalsy()
        expect(HTMLMediaElement.prototype.play).not.toHaveBeenCalled()
      })
    })
  })

  describe('when the browser ends the camera track', () => {
    const cam = () => screen.getByRole('dialog', { name: /Camera/ }).getAttribute('data-cam')
    const video = () => screen.getByTestId('cam-video') as HTMLVideoElement
    // Chromium: a restart at the new size that fails rejects AND ends the track.
    const failedRestart = () =>
      fakeStream((track) => {
        track.die()
        return Promise.reject(new DOMException('x', 'OverconstrainedError'))
      })
    const inTurn = (...streams: MediaStream[]) => {
      const left = [...streams]
      return mockMedia(() => (left.length ? Promise.resolve(left.shift()!) : Promise.reject(domErr('NotReadableError'))))
    }

    it('size request killed the track: opens once more without a size, then live', async () => {
      const first = failedRestart()
      const second = fakeStream()
      const gum = inTurn(first.stream, second.stream)
      setup()
      expect(await shutter()).toBeInTheDocument()
      expect(gum).toHaveBeenCalledTimes(2)
      expect(gum).toHaveBeenLastCalledWith({ video: { facingMode: 'environment' }, audio: false })
      expect(second.track.applyConstraints).not.toHaveBeenCalled()
      expect(video().srcObject).toBe(second.stream)
    })

    it('size request refused but the track still runs: no second open', async () => {
      const { stream } = fakeStream(() => Promise.reject(new DOMException('x', 'OverconstrainedError')))
      const gum = inTurn(stream)
      setup()
      expect(await shutter()).toBeInTheDocument()
      expect(gum).toHaveBeenCalledOnce()
      expect(video().srcObject).toBe(stream)
    })

    it.each([
      ['NotAllowedError', 'denied'],
      ['NotReadableError', 'none'],
    ])('second open fails with %s -> %s, like a first open', async (name, state) => {
      const gum = mockMedia(() => Promise.reject(domErr(name)))
      gum.mockResolvedValueOnce(failedRestart().stream)
      setup()
      expect(await screen.findByRole('alert')).toBeInTheDocument()
      expect(cam()).toBe(state)
      expect(gum).toHaveBeenCalledTimes(2)
    })

    it('ends while live: one reopen without a size, a second end gives "none"; shots are kept and can be handed over', async () => {
      const [a, b] = [fakeStream(), fakeStream()]
      const gum = inTurn(a.stream, b.stream)
      const { user, onShots } = setup()
      await user.click(await shutter())
      await act(async () => a.track.die())
      expect(await shutter()).toBeInTheDocument()
      expect(b.track.applyConstraints).not.toHaveBeenCalled()
      expect(screen.getByTestId('cam-taken')).toHaveTextContent('1 taken')

      await user.click(await shutter())
      await act(async () => b.track.die())
      expect(cam()).toBe('none')
      expect(gum).toHaveBeenCalledTimes(2)
      await user.click(screen.getByRole('button', { name: /Done/ }))
      expect(onShots.mock.calls[0][0]).toHaveLength(2)
    })

    it('Choose photos instead also hands over the shots taken before the camera was lost', async () => {
      const a = fakeStream()
      inTurn(a.stream)
      const { user, onShots, onPickInstead } = setup()
      await user.click(await shutter())
      await act(async () => a.track.die())
      await user.click(screen.getByRole('button', { name: /Choose photos instead/ }))
      expect(onShots).toHaveBeenCalledOnce()
      expect(onShots.mock.calls[0][0]).toHaveLength(1)
      expect(onPickInstead).toHaveBeenCalledOnce()
    })

    it('a tap on a dead track takes no stale shot', async () => {
      const { stream, track } = fakeStream()
      inTurn(stream)
      setup()
      const btn = await shutter()
      track.readyState = 'ended' // the event has not arrived yet, the video still shows the last frame
      await act(async () => btn.click())
      expect(HTMLCanvasElement.prototype.toBlob).not.toHaveBeenCalled()
      expect(screen.getByTestId('cam-taken')).toHaveTextContent('none yet')
    })

    it('closing during the reopen stops the new track as soon as it arrives', async () => {
      const a = fakeStream()
      const b = fakeStream()
      let arrive!: (s: MediaStream) => void
      const gum = mockMedia(() => new Promise((r) => (arrive = r)))
      gum.mockResolvedValueOnce(a.stream)
      const { unmount } = setup()
      await shutter()
      await act(async () => a.track.die())
      expect(cam()).toBe('asking')
      expect(video().srcObject).toBeNull()
      unmount()
      await act(async () => arrive(b.stream))
      expect(b.track.stop).toHaveBeenCalledOnce()
      expect(gum).toHaveBeenCalledTimes(2)
    })

    it('closing after a reopen stops the newest track', async () => {
      const [a, b] = [fakeStream(), fakeStream()]
      inTurn(a.stream, b.stream)
      const { unmount } = setup()
      await shutter()
      await act(async () => a.track.die())
      await shutter()
      unmount()
      expect(b.track.stop).toHaveBeenCalledOnce()
    })

    it('a track that ends after closing reopens nothing', async () => {
      const a = fakeStream()
      const gum = inTurn(a.stream, fakeStream().stream)
      const { unmount } = setup()
      await shutter()
      unmount()
      await act(async () => a.track.die())
      expect(gum).toHaveBeenCalledOnce()
    })

    it('closing during the size request: a restart that fails later reopens nothing', async () => {
      let fail!: (e: unknown) => void
      const { stream, track } = fakeStream(() => new Promise((_, r) => (fail = r)))
      const gum = inTurn(stream, fakeStream().stream)
      const { unmount } = setup()
      await waitFor(() => expect(track.applyConstraints).toHaveBeenCalledOnce())
      unmount()
      expect(track.readyState).toBe('ended')
      await act(async () => fail(new DOMException('x', 'OverconstrainedError')))
      expect(gum).toHaveBeenCalledOnce()
    })
  })

  it('takes a shot under StrictMode too (effects run, clean up and run again)', async () => {
    mockMedia(() => Promise.resolve(fakeStream().stream))
    const user = userEvent.setup()
    render(
      <StrictMode>
        <CameraModal onShots={vi.fn()} onClose={vi.fn()} onPickInstead={vi.fn()} />
      </StrictMode>,
    )
    await user.click(await shutter())
    expect(await screen.findByText('1 taken')).toBeInTheDocument()
  })

  it('NotAllowedError -> denied with Try again and Choose photos instead', async () => {
    const gum = mockMedia(() => Promise.reject(domErr('NotAllowedError')))
    const { user } = setup()
    expect(await screen.findByRole('alert')).toHaveTextContent('Camera permission denied')

    gum.mockResolvedValueOnce(fakeStream().stream)
    await user.click(screen.getByRole('button', { name: /Try again/ }))
    expect(await shutter()).toBeInTheDocument()
    expect(gum).toHaveBeenCalledTimes(2)

  })

  it('denied -> Choose photos instead calls onPickInstead', async () => {
    mockMedia(() => Promise.reject(domErr('NotAllowedError')))
    const { user, onPickInstead } = setup()
    await user.click(await screen.findByRole('button', { name: /Choose photos instead/ }))
    expect(onPickInstead).toHaveBeenCalledOnce()
  })

  it('NotFoundError -> no camera found, only Choose photos instead', async () => {
    mockMedia(() => Promise.reject(domErr('NotFoundError')))
    setup()
    expect(await screen.findByRole('alert')).toHaveTextContent('No camera found')
    expect(screen.queryByRole('button', { name: /Try again/ })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Choose photos instead/ })).toBeInTheDocument()
  })

  it('no navigator.mediaDevices (plain http) -> no camera state, no getUserMedia call', () => {
    setup()
    expect(screen.getByRole('alert')).toHaveTextContent('No camera found')
    expect(screen.getByRole('button', { name: /Close camera/ })).toHaveFocus()
  })

  it('takes 2 shots and Done hands over 2 JPEG files', async () => {
    mockMedia(() => Promise.resolve(fakeStream().stream))
    const { user, onShots } = setup()
    await user.click(await shutter())
    await user.click(await shutter())
    expect(screen.getByTestId('cam-taken')).toHaveTextContent('2 taken')
    await user.click(screen.getByRole('button', { name: /Done/ }))
    expect(onShots).toHaveBeenCalledOnce()
    const files = onShots.mock.calls[0][0] as File[]
    expect(files).toHaveLength(2)
    for (const f of files) {
      expect(f).toBeInstanceOf(File)
      expect(f.type).toBe('image/jpeg')
      expect(f.name).toMatch(/^camera-\d+\.jpg$/)
    }
  })

  it('a shot has the full size of the video, and its canvas is released after the export', async () => {
    mockMedia(() => Promise.resolve(fakeStream().stream))
    const drawImage = vi.fn()
    vi.mocked(HTMLCanvasElement.prototype.getContext).mockReturnValue({ drawImage } as never)
    const toBlob = vi.mocked(HTMLCanvasElement.prototype.toBlob)
    let during: number[] = []
    toBlob.mockImplementation(function (this: HTMLCanvasElement, cb, type) {
      during = [this.width, this.height]
      cb(new Blob(['jpg'], { type }))
    })
    const { user } = setup()
    await user.click(await shutter())
    expect(await screen.findByText('1 taken')).toBeInTheDocument()
    expect(drawImage).toHaveBeenCalledWith(screen.getByTestId('cam-video'), 0, 0, 1280, 960)
    expect(during).toEqual([1280, 960])
    const canvas = toBlob.mock.contexts[0] as HTMLCanvasElement
    expect([canvas.width, canvas.height]).toEqual([0, 0])
  })

  it('a failed export adds no shot and still releases the canvas', async () => {
    mockMedia(() => Promise.resolve(fakeStream().stream))
    const toBlob = vi.mocked(HTMLCanvasElement.prototype.toBlob)
    toBlob.mockImplementation((cb) => cb(null))
    const { user } = setup()
    await user.click(await shutter())
    const canvas = toBlob.mock.contexts[0] as HTMLCanvasElement
    await waitFor(() => expect([canvas.width, canvas.height]).toEqual([0, 0]))
    expect(screen.getByTestId('cam-taken')).toHaveTextContent('none yet')
  })

  describe('while a shot is being exported', () => {
    // toBlob is held open: finish(blob) ends the export, like a slow 12 MP one.
    async function holdExport() {
      mockMedia(() => Promise.resolve(fakeStream().stream))
      const pending: BlobCallback[] = []
      const toBlob = vi.mocked(HTMLCanvasElement.prototype.toBlob)
      toBlob.mockImplementation((cb) => void pending.push(cb))
      const view = setup()
      const btn = await shutter()
      await waitFor(() => expect(btn).toHaveFocus())
      const finish = (blob: Blob | null = new Blob(['jpg'], { type: 'image/jpeg' })) => act(async () => pending.shift()!(blob))
      return { ...view, btn, toBlob, finish, doneBtn: screen.getByRole('button', { name: /Done/ }) }
    }

    it('a double tap gives one shot, and the shutter keeps the focus', async () => {
      const { user, btn, toBlob, finish } = await holdExport()
      act(() => {
        btn.click()
        btn.click() // same tick: nothing has re-rendered yet
      })
      await user.click(btn)
      expect(toBlob).toHaveBeenCalledOnce()
      expect(btn).toHaveAttribute('aria-disabled', 'true')
      expect(btn).toHaveFocus()
      await finish()
      expect(screen.getByTestId('cam-taken')).toHaveTextContent('1 taken')
      expect(btn).not.toHaveAttribute('aria-disabled')
      await user.click(btn) // usable again
      expect(toBlob).toHaveBeenCalledTimes(2)
    })

    it('Done waits for the shot: ignored during the export, hands it over after', async () => {
      const { user, btn, finish, doneBtn, onShots, onClose } = await holdExport()
      await user.click(btn)
      expect(doneBtn).toHaveAttribute('aria-disabled', 'true')
      await user.click(doneBtn)
      expect(onShots).not.toHaveBeenCalled()
      expect(onClose).not.toHaveBeenCalled()
      await finish()
      expect(doneBtn).not.toHaveAttribute('aria-disabled')
      await user.click(doneBtn)
      expect(onShots).toHaveBeenCalledOnce()
      expect(onShots.mock.calls[0][0]).toHaveLength(1)
    })

    it('a failed export or a failed draw frees the shutter again', async () => {
      const { user, btn, toBlob, finish } = await holdExport()
      await user.click(btn)
      await finish(null)
      expect(btn).not.toHaveAttribute('aria-disabled')

      const getContext = vi.mocked(HTMLCanvasElement.prototype.getContext)
      getContext.mockReturnValueOnce({
        drawImage: () => {
          throw new Error('draw failed')
        },
      } as never)
      await user.click(btn)
      expect(toBlob).toHaveBeenCalledOnce() // the failed draw never got to the export
      expect(btn).not.toHaveAttribute('aria-disabled')
      expect(screen.getByTestId('cam-taken')).toHaveTextContent('none yet')

      getContext.mockReturnValueOnce(null) // no 2d context: no blank shot
      await user.click(btn)
      expect(toBlob).toHaveBeenCalledOnce()
      expect(btn).not.toHaveAttribute('aria-disabled')

      await user.click(btn)
      await finish()
      expect(screen.getByTestId('cam-taken')).toHaveTextContent('1 taken')
    })

    it('Esc still closes; an export that ends after that leaves no object URL behind', async () => {
      const { user, btn, toBlob, finish, onClose, onShots, unmount } = await holdExport()
      await user.click(btn)
      await user.keyboard('{Escape}')
      expect(onClose).toHaveBeenCalledOnce()
      unmount()
      await finish()
      expect(URL.createObjectURL).not.toHaveBeenCalled()
      expect(onShots).not.toHaveBeenCalled()
      const canvas = toBlob.mock.contexts[0] as HTMLCanvasElement
      expect([canvas.width, canvas.height]).toEqual([0, 0])
    })
  })

  it('Done with no shots just closes', async () => {
    mockMedia(() => Promise.resolve(fakeStream().stream))
    const { user, onShots, onClose } = setup()
    await shutter()
    await user.click(screen.getByRole('button', { name: /Done/ }))
    expect(onShots).not.toHaveBeenCalled()
    expect(onClose).toHaveBeenCalledOnce()
  })

  it('X and Esc call onClose; unmount stops every track', async () => {
    const { stream, track } = fakeStream()
    mockMedia(() => Promise.resolve(stream))
    const { user, onClose, unmount } = setup()
    await shutter()
    await user.keyboard('{Escape}')
    await user.click(screen.getByRole('button', { name: /Close camera/ }))
    expect(onClose).toHaveBeenCalledTimes(2)
    expect(track.stop).not.toHaveBeenCalled()
    unmount()
    expect(track.stop).toHaveBeenCalledOnce()
  })

  it('stops the stream that arrives after the modal already closed', async () => {
    const { stream, track } = fakeStream()
    let resolve!: (s: MediaStream) => void
    mockMedia(() => new Promise((r) => (resolve = r)))
    const { unmount } = setup()
    unmount()
    await act(async () => resolve(stream))
    expect(track.stop).toHaveBeenCalledOnce()
  })

  it('traps Tab inside the dialog', async () => {
    mockMedia(() => Promise.resolve(fakeStream().stream))
    const { user } = setup()
    // The shutter takes focus in a passive effect that can land after findBy resolves. Wait for it,
    // otherwise it steals focus back from done.focus() below (the old flake).
    await waitFor(async () => expect(await shutter()).toHaveFocus())
    const close = screen.getByRole('button', { name: /Close camera/ })
    const done = screen.getByRole('button', { name: /Done/ })
    done.focus()
    await user.tab()
    expect(close).toHaveFocus()
    await user.tab({ shift: true })
    expect(done).toHaveFocus()
  })

  it('returns focus to the opener on unmount', async () => {
    const opener = document.createElement('button')
    document.body.append(opener)
    opener.focus()
    mockMedia(() => Promise.resolve(fakeStream().stream))
    const { unmount } = setup()
    await waitFor(async () => expect(await shutter()).toHaveFocus())
    unmount()
    expect(opener).toHaveFocus()
    opener.remove()
  })
})
