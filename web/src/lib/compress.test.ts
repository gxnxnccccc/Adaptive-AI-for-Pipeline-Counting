import { afterEach, describe, expect, it, vi } from 'vitest'
import { compressImage, formatBytes, targetSize } from './compress'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('targetSize', () => {
  it('scales the long side down to maxSide and keeps aspect', () => {
    expect(targetSize(4000, 3000)).toEqual({ width: 3072, height: 2304 })
    expect(targetSize(3000, 4000)).toEqual({ width: 2304, height: 3072 })
    expect(targetSize(1000, 500, 400)).toEqual({ width: 400, height: 200 })
  })

  it('never upscales', () => {
    expect(targetSize(800, 600)).toEqual({ width: 800, height: 600 })
    expect(targetSize(3072, 100)).toEqual({ width: 3072, height: 100 })
  })

  it('does not shrink a 2048-3072 px photo (the model loses pipes on big loads below that)', () => {
    expect(targetSize(2049, 1500)).toEqual({ width: 2049, height: 1500 })
    expect(targetSize(1920, 2560)).toEqual({ width: 1920, height: 2560 })
  })

  it('rounds to whole pixels and never returns 0', () => {
    expect(targetSize(3001, 1999, 1000)).toEqual({ width: 1000, height: 666 })
    expect(targetSize(10000, 1, 100)).toEqual({ width: 100, height: 1 })
  })
})

describe('formatBytes', () => {
  it('formats B, KB and MB', () => {
    expect(formatBytes(512)).toBe('512 B')
    expect(formatBytes(380 * 1024)).toBe('380 KB')
    expect(formatBytes(2.4 * 1024 * 1024)).toBe('2.4 MB')
    expect(formatBytes(0)).toBe('0 B')
  })
})

describe('compressImage', () => {
  function stubCanvas(outBytes: number) {
    const ctx = { drawImage: vi.fn() }
    vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue({ width: 4000, height: 3000, close: vi.fn() }))
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(ctx as unknown as CanvasRenderingContext2D)
    const toBlob = vi
      .spyOn(HTMLCanvasElement.prototype, 'toBlob')
      .mockImplementation((cb) => cb(new Blob([new Uint8Array(outBytes)], { type: 'image/jpeg' })))
    return { ctx, toBlob }
  }

  it('draws at target size and returns a smaller JPEG named .jpg', async () => {
    const { ctx, toBlob } = stubCanvas(300)
    const original = new File([new Uint8Array(1000)], 'yard.photo.png', { type: 'image/png' })

    const out = await compressImage(original)

    expect(ctx.drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 3072, 2304)
    expect(toBlob).toHaveBeenCalledWith(expect.any(Function), 'image/jpeg', 0.8)
    expect(out.file.name).toBe('yard.photo.jpg')
    expect(out.file.type).toBe('image/jpeg')
    expect(out.originalBytes).toBe(1000)
    expect(out.compressedBytes).toBe(300)
  })

  it('returns the natural size of the compressed file', async () => {
    stubCanvas(300)
    const out = await compressImage(new File([new Uint8Array(1000)], 'a.png'))
    expect(out).toMatchObject({ width: 3072, height: 2304 })
  })

  it('releases the canvas after the export, without changing the returned size', async () => {
    const { toBlob } = stubCanvas(300)
    let during: number[] = []
    toBlob.mockImplementation(function (this: HTMLCanvasElement, cb) {
      during = [this.width, this.height]
      cb(new Blob([new Uint8Array(300)], { type: 'image/jpeg' }))
    })
    const out = await compressImage(new File([new Uint8Array(1000)], 'a.png'))
    const canvas = toBlob.mock.contexts[0] as HTMLCanvasElement
    expect(during).toEqual([3072, 2304]) // not released too early
    expect([canvas.width, canvas.height]).toEqual([0, 0])
    expect(out).toMatchObject({ width: 3072, height: 2304, compressedBytes: 300 })
  })

  it('passes maxSide and quality options through', async () => {
    const { ctx, toBlob } = stubCanvas(10)
    await compressImage(new File([new Uint8Array(100)], 'a.jpg'), { maxSide: 400, quality: 0.6 })
    expect(ctx.drawImage).toHaveBeenCalledWith(expect.anything(), 0, 0, 400, 300)
    expect(toBlob).toHaveBeenCalledWith(expect.any(Function), 'image/jpeg', 0.6)
  })

  it('returns the original file unchanged when compression makes it bigger', async () => {
    stubCanvas(5000)
    const original = new File([new Uint8Array(1000)], 'small.jpg', { type: 'image/jpeg' })

    const out = await compressImage(original)

    expect(out.file).toBe(original)
    expect(out.originalBytes).toBe(1000)
    expect(out.compressedBytes).toBe(1000)
  })

  it('returns the decoded size of the original when it is sent as is', async () => {
    stubCanvas(5000)
    const out = await compressImage(new File([new Uint8Array(1000)], 'small.jpg', { type: 'image/jpeg' }))
    expect(out).toMatchObject({ width: 4000, height: 3000 })
  })

  it('rejects when JPEG export fails, and still releases the canvas', async () => {
    const { toBlob } = stubCanvas(0)
    toBlob.mockImplementation((cb) => cb(null))
    await expect(compressImage(new File(['x'], 'a.jpg'))).rejects.toThrow('JPEG export failed')
    const canvas = toBlob.mock.contexts[0] as HTMLCanvasElement
    expect([canvas.width, canvas.height]).toEqual([0, 0])
  })
})
