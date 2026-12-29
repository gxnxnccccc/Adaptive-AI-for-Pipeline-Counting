import { useEffect } from 'react'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { uploadImages } from '@/lib/api'
import { AuthProvider } from '@/lib/auth'
import { compressImage } from '@/lib/compress'
import { DetectionSessionProvider, useDetectionSession, type SessionPhoto } from '@/lib/detection-session'
import type { CountsResponse } from '@/lib/detection'
import { setLang } from '@/lib/i18n'
import { checkImageQuality, type Quality } from '@/lib/quality'
import { TOAST_MS } from '@/components/Toast'
import Processing from './Processing'

vi.mock('@/lib/api', () => ({ uploadImages: vi.fn(), getHealth: vi.fn(() => Promise.resolve(true)) }))
vi.mock('@/lib/quality', async (orig) => ({ ...(await orig<typeof import('@/lib/quality')>()), checkImageQuality: vi.fn() }))
vi.mock('@/lib/compress', async (orig) => ({ ...(await orig<typeof import('@/lib/compress')>()), compressImage: vi.fn() }))
// Camera modal stand-in: one shot, then Done (the real modal is covered in CameraModal.test.tsx).
vi.mock('@/components/CameraModal', () => ({
  canUseLiveCamera: () => true,
  default: ({ onShots }: { onShots: (files: File[]) => void }) => (
    <button type="button" onClick={() => onShots([new File(['j'], 'camera-1700000000000.jpg', { type: 'image/jpeg' })])}>
      fake shot + done
    </button>
  ),
}))

const mockUpload = vi.mocked(uploadImages)
const mockQuality = vi.mocked(checkImageQuality)
const mockCompress = vi.mocked(compressImage)

const MB = 1024 * 1024
const OK: Quality = { brightness: 'ok', blur: 'ok' }

function photo(name: string, bytes = 3 * MB, type = 'image/jpeg') {
  const f = new File(['x'], name, { type })
  Object.defineProperty(f, 'size', { value: bytes })
  return f
}
const photos = (n: number) => Array.from({ length: n }, (_, i) => photo(`IMG_${i + 1}.jpg`))

// Compressed copy: 400 KB, remembered per original so tests can check what was uploaded.
const compressed = new Map<File, File>()
function fakeCompress(file: File) {
  const out = new File(['c'], file.name.replace(/\.\w+$/, '') + '.jpg', { type: 'image/jpeg' })
  Object.defineProperty(out, 'size', { value: 400 * 1024 })
  compressed.set(file, out)
  return Promise.resolve({ file: out, originalBytes: file.size, compressedBytes: 400 * 1024, width: 800, height: 600 })
}

function img(n: number, count: number, error: string | null = null) {
  return {
    image_id: `img_${n}`,
    filename: `IMG_${n}.jpg`,
    count: error ? null : count,
    crop_box: null,
    pipes: [],
    quality: error ? null : { brightness: 'ok' },
    original_bytes: 1,
    error,
  }
}

function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

let session: ReturnType<typeof useDetectionSession>
function ResultProbe() {
  const s = useDetectionSession()
  useEffect(() => {
    session = s
  })
  return <p data-testid="result-page">{s.batchId}</p>
}

function renderPage() {
  const user = userEvent.setup()
  render(
    <MemoryRouter initialEntries={['/processing']}>
      <AuthProvider>
        <DetectionSessionProvider>
          <Routes>
            <Route path="/processing" element={<Processing />} />
            <Route path="/result" element={<ResultProbe />} />
          </Routes>
        </DetectionSessionProvider>
      </AuthProvider>
    </MemoryRouter>,
  )
  return user
}

// This file runs in English: every query below targets English text only.
const pick = () => screen.getByLabelText(/Tap to choose photos/)
const rows = () => (screen.queryByTestId('queue-rows') ? within(screen.getByTestId('queue-rows')).queryAllByRole('listitem') : [])
const cta = () => screen.getByTestId('detect-cta')
const readyRows = () => rows().filter((r) => r.dataset.s === 'ready')
const size = (row: HTMLElement) => row.querySelector('[data-size]')

async function addReady(user: ReturnType<typeof userEvent.setup>, files: File[]) {
  await user.upload(pick(), files)
  await waitFor(() => expect(readyRows()).toHaveLength(files.length))
}

beforeEach(() => {
  setLang('en')
  localStorage.clear()
  localStorage.setItem('spds.operator', 'OP-7')
  let n = 0
  URL.createObjectURL = vi.fn(() => `blob:fake-${n++}`)
  URL.revokeObjectURL = vi.fn()
  compressed.clear()
  mockUpload.mockReset()
  mockQuality.mockReset().mockResolvedValue(OK)
  mockCompress.mockReset().mockImplementation(fakeCompress)
})

describe('Processing queue: prepare', () => {
  it('shows the drop zone and limit line, and no Upload button with 0 photos', () => {
    renderPage()
    expect(screen.getByText(/Tap to choose photos/)).toBeInTheDocument()
    expect(screen.getByTestId('queue-count')).toHaveTextContent('Max 10 photos, 15 MB each (0/10)')
    expect(screen.queryByTestId('detect-cta')).not.toBeInTheDocument()
  })

  it('adding 3 files shows 3 rows that reach ready with size lines', async () => {
    const user = renderPage()
    await addReady(user, photos(3))
    expect(rows()).toHaveLength(3)
    for (const r of rows()) expect(size(r)).toHaveTextContent('3.0 MB → 400 KB −87%')
    expect(screen.getByTestId('queue-count')).toHaveTextContent('3/10')
    expect(cta()).toBeEnabled()
    expect(cta()).toHaveTextContent('Upload 3')
  })

  it('prepares one photo at a time: checking -> compressing -> ready', async () => {
    const q = deferred<Quality>()
    const c = deferred<Awaited<ReturnType<typeof compressImage>>>()
    mockQuality.mockReturnValueOnce(q.promise)
    mockCompress.mockReturnValueOnce(c.promise)
    const user = renderPage()
    const [a, b] = photos(2)
    await user.upload(pick(), [a, b])

    const [r1, r2] = rows()
    await waitFor(() => expect(r1.dataset.s).toBe('checking'))
    expect(size(r1)).toHaveTextContent(/^3\.0 MB$/)
    expect(within(r1).getByText(/Queued/)).toBeInTheDocument()
    expect(r2.dataset.s).toBe('queued')
    expect(cta()).toBeDisabled()
    expect(cta()).toHaveTextContent(/Preparing photos/)

    q.resolve(OK)
    await waitFor(() => expect(r1.dataset.s).toBe('compressing'))
    expect(size(r1)).toHaveTextContent('3.0 MB → …')
    expect(r2.dataset.s).toBe('queued')

    c.resolve({ file: new File(['c'], 'IMG_1.jpg'), originalBytes: a.size, compressedBytes: 400 * 1024, width: 800, height: 600 })
    await waitFor(() => expect(readyRows()).toHaveLength(2))
    expect(mockQuality).toHaveBeenCalledTimes(2)
  })

  it('selecting 11 files keeps 10 rows and says why', async () => {
    const user = renderPage()
    await user.upload(pick(), photos(11))
    expect(rows()).toHaveLength(10)
    expect(screen.getByRole('alert')).toHaveTextContent(/Max 10 photos/)
  })

  it('rejects a file over 15 MB and a non-image with clear messages', async () => {
    const user = userEvent.setup({ applyAccept: false })
    renderPage()
    await user.upload(pick(), [photo('big.jpg', 16 * MB), photo('notes.txt', 10, 'text/plain'), photo('ok.jpg')])
    expect(rows()).toHaveLength(1)
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent(/big\.jpg is over 15 MB/)
    expect(alert).toHaveTextContent(/notes\.txt is not an image/)
  })

  it('skips a photo that is already in the list (picked again, or twice in one pick) and says so', async () => {
    const user = renderPage()
    const [a, b] = photos(2)
    await addReady(user, [a])
    expect(screen.queryByTestId('dupes')).toBeNull()

    await user.upload(pick(), [a, b, b])
    await waitFor(() => expect(readyRows()).toHaveLength(2))
    expect(rows().map((r) => within(r).getByTitle(/IMG_/).textContent)).toEqual(['IMG_1.jpg', 'IMG_2.jpg'])
    expect(screen.getByTestId('dupes')).toHaveTextContent('Skipped 2 photos already in the list')
    expect(screen.queryByRole('alert')).toBeNull() // not an error

    // A photo with the same name but a different file is not a duplicate.
    await user.upload(pick(), [photo('IMG_1.jpg', 2 * MB)])
    await waitFor(() => expect(readyRows()).toHaveLength(3))
    expect(screen.queryByTestId('dupes')).toBeNull()
  })

  it('a small saving shows only the size that will be sent', async () => {
    mockCompress.mockImplementation((file: File) =>
      Promise.resolve({ file, originalBytes: file.size, compressedBytes: 2.85 * MB, width: 800, height: 600 }),
    )
    const user = renderPage()
    await addReady(user, photos(1))
    expect(size(rows()[0])).toHaveTextContent(/^2\.9 MB$/)
  })

  it('remove drops the row and revokes its thumbnail URL', async () => {
    const user = renderPage()
    await addReady(user, photos(3))
    await user.click(screen.getByRole('button', { name: /Remove IMG_2\.jpg/ }))
    expect(rows()).toHaveLength(2)
    expect(screen.queryByText('IMG_2.jpg')).not.toBeInTheDocument()
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(1)
    expect(cta()).toHaveTextContent('Upload 2')
  })

  it('a dark and a blurry photo show warning chips with hints but never block Detect', async () => {
    mockQuality.mockResolvedValueOnce(OK).mockResolvedValueOnce({ brightness: 'dark', blur: 'ok' }).mockResolvedValueOnce({ brightness: 'ok', blur: 'blurry' })
    const user = renderPage()
    await addReady(user, photos(3))
    const [r1, r2, r3] = rows()
    // Clean photo: a green OK chip; photos with a warning get no OK chip.
    expect(within(r1).getByTestId('photo-ok')).toHaveTextContent('Photo OK')
    expect(within(r2).queryByTestId('photo-ok')).toBeNull()
    expect(within(r3).queryByTestId('photo-ok')).toBeNull()
    expect(within(r2).getByText(/Too dark, retake with more light/)).toBeInTheDocument()
    expect(within(r3).getByText(/Blurry/)).toBeInTheDocument()
    expect(cta()).toBeEnabled()
    expect(cta()).toHaveTextContent('Upload 3')
    expect(screen.getByText(/2 photos have warnings/)).toBeInTheDocument()
  })

  it("a photo that can't be decoded fails and is not uploaded", async () => {
    mockQuality.mockResolvedValueOnce(OK).mockRejectedValueOnce(new Error('decode'))
    mockUpload.mockResolvedValue({ batch_id: 'b1', images: [img(1, 10)] } as CountsResponse)
    const user = renderPage()
    const files = photos(2)
    await user.upload(pick(), files)
    await waitFor(() => expect(readyRows()).toHaveLength(1))
    expect(await within(rows()[1]).findByText(/Can't read this photo/)).toBeInTheDocument()
    expect(cta()).toHaveTextContent('Upload 1')
    await user.click(cta())
    expect(mockUpload.mock.calls[0][0]).toEqual([compressed.get(files[0])])
  })
})

describe('Processing queue: detect', () => {
  it('while running: shared status on every row, Detect + remove + inputs disabled', async () => {
    mockUpload.mockReturnValue(new Promise(() => {}))
    const user = renderPage()
    await addReady(user, photos(2))
    await user.click(cta())
    // Both rows show the shared status (the Upload button says 'Uploading…' too, so look inside the rows).
    expect(rows()).toHaveLength(2)
    for (const r of rows()) expect(within(r).getByText('Uploading…')).toBeInTheDocument()
    expect(cta()).toBeDisabled()
    expect(screen.getByText(/Keep this page open/)).toBeInTheDocument()
    for (const b of screen.getAllByRole('button', { name: /Remove/ })) expect(b).toBeDisabled()
    expect(pick()).toBeDisabled()
    expect(cta()).toHaveTextContent('Uploading…')
  })

  it('an API error shows the red banner, keeps the photos ready, and Try again re-sends', async () => {
    mockUpload.mockRejectedValueOnce(new Error('Upload failed: 503 Service Unavailable'))
    const user = renderPage()
    await addReady(user, photos(3))
    await user.click(cta())
    const banner = await screen.findByTestId('upload-error')
    expect(banner).toHaveTextContent(/Your photos are kept/)
    expect(banner).toHaveTextContent(/503/)
    expect(readyRows()).toHaveLength(3)
    expect(cta()).toBeEnabled()
    expect(cta()).toHaveTextContent(/Try again/)

    mockUpload.mockReturnValueOnce(new Promise(() => {}))
    await user.click(cta())
    expect(mockUpload).toHaveBeenCalledTimes(2)
    expect(screen.queryByTestId('upload-error')).not.toBeInTheDocument()
  })

  it('after an API error the ✕ is shown, enabled, and removes the row (tester)', async () => {
    mockUpload.mockRejectedValueOnce(new Error('Upload failed: 503 Service Unavailable'))
    const user = renderPage()
    await addReady(user, photos(3))
    await user.click(cta())
    await screen.findByTestId('upload-error')
    const removes = screen.getAllByRole('button', { name: /Remove/ })
    expect(removes).toHaveLength(3)
    for (const b of removes) expect(b).toBeEnabled()
    await user.click(screen.getByRole('button', { name: /Remove IMG_2\.jpg/ }))
    expect(rows()).toHaveLength(2)
    expect(screen.queryByRole('button', { name: /Remove IMG_2\.jpg/ })).toBeNull()
    expect(screen.getAllByRole('button', { name: /Remove/ })).toHaveLength(2)
  })

  it('success: one request with the compressed files, start() with original + upload, then /result', async () => {
    mockUpload.mockResolvedValue({ batch_id: 'b9', images: [img(1, 44), img(2, 40), img(3, 36)] } as CountsResponse)
    const user = renderPage()
    const files = photos(3)
    await addReady(user, files)
    await user.upload(pick(), [files[0]]) // a duplicate -> "Skipped 1" line
    expect(screen.getByTestId('dupes')).toBeInTheDocument()
    await user.click(cta())

    expect(mockUpload).toHaveBeenCalledTimes(1)
    expect(mockUpload.mock.calls[0][0]).toEqual(files.map((f) => compressed.get(f)))
    expect(mockUpload.mock.calls[0][1]).toBe('OP-7')
    expect(await screen.findByTestId('done-banner')).toHaveTextContent('Detection complete: counted 120 pipes.')
    // Done: the picking-step lines are gone and the picker is replaced by "review first".
    expect(screen.queryByTestId('dupes')).toBeNull()
    expect(screen.queryByTestId('dropzone')).toBeNull()
    expect(screen.getByTestId('review-first')).toHaveTextContent('Review these results first')

    // No auto-navigation: the CTA turns into Review results.
    expect(screen.queryByTestId('result-page')).not.toBeInTheDocument()
    expect(cta()).toHaveTextContent('Review results')
    await user.click(cta())
    expect(screen.getByTestId('result-page')).toHaveTextContent('b9')
    expect(session.photos).toHaveLength(3)
    session.photos.forEach((p, i) => {
      expect(p.original).toBe(files[i])
      expect(p.upload).toBe(compressed.get(files[i]))
      expect(p.originalBytes).toBe(3 * MB)
      expect(p.uploadBytes).toBe(400 * 1024)
      expect(p.quality).toEqual(OK)
      expect(p.result.imageId).toBe(`img_${i + 1}`)
    })
  })

  it('done: rows show no remove button (removing happens on Review)', async () => {
    mockUpload.mockResolvedValue({ batch_id: 'b3', images: [img(1, 44), img(2, 0, 'cannot decode image')] } as CountsResponse)
    const user = renderPage()
    await addReady(user, photos(2))
    expect(screen.getAllByRole('button', { name: /Remove/ })).toHaveLength(2)
    await user.click(cta())
    await screen.findByTestId('done-banner')
    expect(rows()).toHaveLength(2)
    expect(screen.queryAllByRole('button', { name: /Remove/ })).toHaveLength(0)
  })

  it('a photo the API failed is shown failed with its reason; Review results opens /result', async () => {
    mockUpload.mockResolvedValue({ batch_id: 'b2', images: [img(1, 44), img(2, 0, 'cannot decode image')] } as CountsResponse)
    const user = renderPage()
    await addReady(user, photos(2))
    await user.click(cta())
    const banner = await screen.findByTestId('done-banner')
    expect(banner).toHaveTextContent(/Detection complete: counted 44 pipes\.1 failed/)
    const [r1, r2] = rows()
    expect(within(r1).getByText('44')).toBeInTheDocument()
    expect(within(r2).getByText('Failed')).toBeInTheDocument()
    expect(within(r2).getByText(/cannot decode image/)).toBeInTheDocument()

    await user.click(cta())
    expect(screen.getByTestId('result-page')).toHaveTextContent('b2')
    expect(session.photos.map((p) => p.result.error)).toEqual([null, 'cannot decode image'])
  })
})

describe('Processing queue: lifecycle (tester)', () => {
  it('removing a photo mid-prepare does not crash or bring it back; a removed queued photo is skipped', async () => {
    const q = deferred<Quality>()
    mockQuality.mockReturnValueOnce(q.promise)
    const user = renderPage()
    await user.upload(pick(), photos(3))
    const [r1] = rows()
    await waitFor(() => expect(r1.dataset.s).toBe('checking'))
    // Drop the photo being checked, and a queued one.
    await user.click(screen.getByRole('button', { name: /Remove IMG_1\.jpg/ }))
    await user.click(screen.getByRole('button', { name: /Remove IMG_3\.jpg/ }))
    q.resolve(OK)
    await waitFor(() => expect(readyRows()).toHaveLength(1))
    expect(rows()).toHaveLength(1)
    expect(screen.queryByText('IMG_1.jpg')).not.toBeInTheDocument()
    expect(screen.queryByText('IMG_3.jpg')).not.toBeInTheDocument()
    // IMG_1 (in flight) + IMG_2; IMG_3 never prepared.
    expect(mockQuality).toHaveBeenCalledTimes(2)
    expect(cta()).toHaveTextContent('Upload 1')
  })

  it('unmount revokes every thumbnail URL', async () => {
    const user = userEvent.setup()
    const { unmount } = render(
      <MemoryRouter initialEntries={['/processing']}>
        <AuthProvider>
          <DetectionSessionProvider>
            <Processing />
          </DetectionSessionProvider>
        </AuthProvider>
      </MemoryRouter>,
    )
    await addReady(user, photos(3))
    unmount()
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(3)
  })
})

describe('Processing queue: plain http on the LAN (C4 phone run)', () => {
  it('without crypto.randomUUID (insecure context), picking a photo still adds a row that reaches ready', async () => {
    const real = globalThis.crypto
    vi.stubGlobal('crypto', { getRandomValues: (a: Uint8Array) => real.getRandomValues(a) })
    try {
      const user = renderPage()
      await addReady(user, photos(2))
      expect(rows()).toHaveLength(2)
      expect(cta()).toHaveTextContent('Upload 2')
    } finally {
      vi.unstubAllGlobals()
    }
  })
})

describe('Processing queue: camera (6b)', () => {
  it('a camera shot goes through the same add path and reaches ready', async () => {
    const user = renderPage()
    await user.click(screen.getByRole('button', { name: /Take photo/ }))
    await user.click(screen.getByRole('button', { name: 'fake shot + done' }))
    await waitFor(() => expect(readyRows()).toHaveLength(1))
    expect(rows()[0]).toHaveTextContent('camera-1700000000000.jpg')
    expect(mockQuality).toHaveBeenCalledOnce()
    expect(mockCompress).toHaveBeenCalledOnce()
    expect(screen.queryByRole('button', { name: 'fake shot + done' })).not.toBeInTheDocument()
  })
})

// Saved DO toast + an open detection session (8c leftovers).
function SessionProbe() {
  const s = useDetectionSession()
  useEffect(() => {
    session = s
  })
  return null
}
function renderWithSession() {
  const user = userEvent.setup()
  render(
    <MemoryRouter initialEntries={['/processing']}>
      <AuthProvider>
        <DetectionSessionProvider>
          <SessionProbe />
          <Routes>
            <Route path="/processing" element={<Processing />} />
            <Route path="/result" element={<ResultProbe />} />
          </Routes>
        </DetectionSessionProvider>
      </AuthProvider>
    </MemoryRouter>,
  )
  return user
}
const kept = (id: string): SessionPhoto => ({
  id,
  original: photo(`${id}.jpg`),
  upload: photo(`${id}-small.jpg`, 1000),
  originalBytes: 3 * MB,
  uploadBytes: 1000,
  width: 800,
  height: 600,
  quality: OK,
  result: { imageId: 'img_1', filename: `${id}.jpg`, count: 2, cropBox: null, pipes: [], brightness: 'ok', originalBytes: 1, error: null },
})

describe('Processing: saved toast + open session (8c)', () => {
  it('toast lives in an always-mounted status region; ✕ closes it', async () => {
    const user = renderWithSession()
    const region = screen.getByRole('status')
    expect(region).toBeEmptyDOMElement()
    act(() => session.setLastSavedDo('DX9'))
    expect(region).toHaveTextContent('Saved DO DX9')
    await user.click(within(region).getByRole('button', { name: /Close/ }))
    expect(region).toBeEmptyDOMElement()
    expect(session.lastSavedDo).toBeNull()
  })

  it('with an unsent review, shows Back to review (link to /result) and keeps the session', async () => {
    const user = renderWithSession()
    expect(screen.queryByTestId('session-banner')).not.toBeInTheDocument()
    act(() => session.start('b1', [kept('a')]))
    act(() => session.setEdits('a', { removed: [0], added: [], history: [{ type: 'toggle', index: 0 }] }))
    const back = within(screen.getByTestId('session-banner')).getByRole('link', { name: /Back to review/ })
    expect(back).toHaveAttribute('href', '/result')
    await user.click(back)
    expect(screen.getByTestId('result-page')).toHaveTextContent('b1')
    expect(session.edits.a.removed).toEqual([0])
  })

  it('Detect with an unsent review asks first: No keeps the review, Yes starts the new detection', async () => {
    mockUpload.mockResolvedValue({ batch_id: 'b9', images: [img(1, 44)] } as CountsResponse)
    const user = renderWithSession()
    act(() => session.start('b1', [kept('a')]))
    act(() => session.setEdits('a', { removed: [0], added: [], history: [{ type: 'toggle', index: 0 }] }))
    await addReady(user, photos(1))
    await user.click(cta())
    expect(screen.getByRole('alertdialog')).toHaveAccessibleName(/Start a new detection\?/)
    expect(mockUpload).not.toHaveBeenCalled()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    await user.click(cta())
    await user.click(screen.getByRole('button', { name: /No, keep it/ }))
    expect(mockUpload).not.toHaveBeenCalled()
    expect(session.batchId).toBe('b1')
    expect(session.edits.a.removed).toEqual([0])

    await user.click(cta())
    await user.click(screen.getByRole('button', { name: /Yes, detect/ }))
    expect(mockUpload).toHaveBeenCalledTimes(1)
    await screen.findByTestId('done-banner')
    await user.click(cta())
    expect(screen.getByTestId('result-page')).toHaveTextContent('b9')
    expect(session.edits).toEqual({})
  })

  it('Detect without a session does not ask', async () => {
    mockUpload.mockResolvedValue({ batch_id: 'b9', images: [img(1, 44)] } as CountsResponse)
    const user = renderWithSession()
    await addReady(user, photos(1))
    await user.click(cta())
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(mockUpload).toHaveBeenCalledTimes(1)
  })
})

describe('Processing: toast auto-hide (8c)', () => {
  it('hides itself after TOAST_MS and clears lastSavedDo', () => {
    vi.useFakeTimers()
    try {
      renderWithSession()
      act(() => session.setLastSavedDo('DX7'))
      expect(screen.getByTestId('saved-toast')).toHaveTextContent('Saved DO DX7')
      act(() => vi.advanceTimersByTime(TOAST_MS - 100))
      expect(screen.getByTestId('saved-toast')).toBeInTheDocument()
      act(() => vi.advanceTimersByTime(200))
      expect(screen.queryByTestId('saved-toast')).not.toBeInTheDocument()
      expect(session.lastSavedDo).toBeNull()
    } finally {
      vi.useRealTimers()
    }
  })
})
