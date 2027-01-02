import { afterEach, describe, expect, it, vi } from 'vitest'
import { COLOR_ADDED, COLOR_LOW, COLOR_OK, drawBoxes, numberLabel, renderAnnotatedPng } from './annotate'
import { NO_EDITS, addBox, toggleRemoved } from './corrections'
import type { DetectedPipe } from './detection'

const pipe = (x: number, c: number): DetectedPipe => ({ box: [x, 0, 10, 10], confidence: c, lowConfidence: c < 0.5 })

function fakeCtx() {
  return { strokeRect: vi.fn(), drawImage: vi.fn(), strokeText: vi.fn(), fillText: vi.fn(), strokeStyle: '', lineWidth: 0, font: '', textAlign: '' }
}

afterEach(() => vi.unstubAllGlobals())

describe('drawBoxes', () => {
  it('draws one rectangle per pipe, low confidence in the other color', () => {
    const ctx = fakeCtx()
    const colors: string[] = []
    ctx.strokeRect.mockImplementation(() => colors.push(ctx.strokeStyle))
    drawBoxes(ctx as unknown as CanvasRenderingContext2D, [pipe(0, 0.9), pipe(20, 0.2), pipe(40, 0.8)], 2)
    expect(ctx.strokeRect).toHaveBeenCalledTimes(3)
    expect(ctx.strokeRect).toHaveBeenCalledWith(20, 0, 10, 10)
    expect(colors).toEqual([COLOR_OK, COLOR_LOW, COLOR_OK])
  })

  it('uses the ui-v2 token colours', () => {
    expect([COLOR_OK, COLOR_LOW, COLOR_ADDED]).toEqual(['#22d3ee', '#fbbf24', '#4ade80'])
  })

  it('draws the corrected boxes: removed model boxes skipped, added boxes in green', () => {
    const ctx = fakeCtx()
    const colors: string[] = []
    ctx.strokeRect.mockImplementation(() => colors.push(ctx.strokeStyle))
    const edits = addBox(toggleRemoved(NO_EDITS, 1), [60, 5, 10, 10])
    drawBoxes(ctx as unknown as CanvasRenderingContext2D, [pipe(0, 0.9), pipe(20, 0.2), pipe(40, 0.8)], 2, edits)
    expect(ctx.strokeRect.mock.calls).toEqual([
      [0, 0, 10, 10],
      [40, 0, 10, 10],
      [60, 5, 10, 10],
    ])
    expect(colors).toEqual([COLOR_OK, COLOR_OK, COLOR_ADDED])
  })
})

describe('renderAnnotatedPng', () => {
  it('draws the photo then N boxes and returns a PNG blob', async () => {
    const ctx = fakeCtx()
    const blob = new Blob(['png'], { type: 'image/png' })
    vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue({ width: 800, height: 600, close: vi.fn() }))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(ctx as unknown as CanvasRenderingContext2D)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((cb) => cb(blob))

    const out = await renderAnnotatedPng(new File(['x'], 'a.png'), [pipe(0, 0.9), pipe(20, 0.2)])
    expect(out).toBe(blob)
    expect(ctx.drawImage).toHaveBeenCalledTimes(1)
    expect(ctx.strokeRect).toHaveBeenCalledTimes(2)
  })

  it('scales the stroke with the image width, even though close() zeroes the bitmap size', async () => {
    const ctx = fakeCtx()
    const bmp = { width: 2048, height: 1536, close: vi.fn(() => (bmp.width = bmp.height = 0)) }
    vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue(bmp))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(ctx as unknown as CanvasRenderingContext2D)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((cb) => cb(new Blob(['png'])))

    await renderAnnotatedPng(new File(['x'], 'a.png'), [pipe(0, 0.9)])
    expect(ctx.lineWidth).toBe(5) // round(2048 / 400)
  })

  it('burns in the corrected boxes when edits are given', async () => {
    const ctx = fakeCtx()
    vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue({ width: 800, height: 600, close: vi.fn() }))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(ctx as unknown as CanvasRenderingContext2D)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((cb) => cb(new Blob(['png'])))

    const edits = addBox(toggleRemoved(NO_EDITS, 0), [60, 5, 10, 10])
    await renderAnnotatedPng(new File(['x'], 'a.png'), [pipe(0, 0.9), pipe(20, 0.2)], edits)
    expect(ctx.strokeRect.mock.calls).toEqual([
      [20, 0, 10, 10],
      [60, 5, 10, 10],
    ])
  })

  it('draws the pipe numbers (outline, then fill) only when asked to', async () => {
    const ctx = fakeCtx()
    vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue({ width: 800, height: 600, close: vi.fn() }))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(ctx as unknown as CanvasRenderingContext2D)
    vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation((cb) => cb(new Blob(['png'])))
    const file = new File(['x'], 'a.png')
    const pipes = [pipe(40, 0.9), pipe(20, 0.2), pipe(0, 0.8)]
    const edits = addBox(toggleRemoved(NO_EDITS, 1), [60, 5, 10, 10])

    await renderAnnotatedPng(file, pipes, edits, false)
    expect(ctx.fillText).not.toHaveBeenCalled()
    expect(ctx.strokeText).not.toHaveBeenCalled()

    const fonts: string[] = []
    ctx.fillText.mockImplementation(() => fonts.push(ctx.font))
    await renderAnnotatedPng(file, pipes, edits, true)
    expect(ctx.textAlign).toBe('center')
    expect(fonts.map((f) => parseFloat(f.split(' ')[1]))).toEqual([2, 1, 3].map((n) => numberLabel([0, 0, 10, 10], n).size))
    const at = (x: number, y: number, n: number) => {
      const l = numberLabel([x, y, 10, 10], n)
      return [String(n), l.x, l.y]
    }
    expect(ctx.fillText.mock.calls).toEqual([at(40, 0, 2), at(0, 0, 1), at(60, 5, 3)])
    expect(ctx.strokeText.mock.calls).toEqual(ctx.fillText.mock.calls)
    expect(ctx.strokeText.mock.invocationCallOrder[0]).toBeLessThan(ctx.fillText.mock.invocationCallOrder[0])
  })
})

describe('numberLabel', () => {
  it('is centred in the box and grows with it', () => {
    const small = numberLabel([100, 200, 40, 40], 7)
    expect(small.x).toBe(120)
    expect(small.y).toBeCloseTo(220 + small.size * 0.35) // baseline: digits are about 0.7 em tall
    expect(numberLabel([100, 200, 80, 80], 7).size).toBeCloseTo(small.size * 2)
  })

  it('shrinks so 3-4 digits plus the outline stay inside the box width', () => {
    const size = (n: number) => numberLabel([0, 0, 40, 40], n).size
    expect(size(3000)).toBeLessThan(size(300))
    expect(size(300)).toBeLessThan(size(7))
    for (const n of [7, 42, 300, 3000]) {
      const { size: s, outline } = numberLabel([0, 0, 40, 40], n)
      expect(String(n).length * 0.6 * s + outline).toBeLessThanOrEqual(40)
    }
  })
})
