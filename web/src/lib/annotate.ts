// Draws pipe boxes onto a canvas and downloads files. Box numbers come from detection.ts (toRect).
import { pipeNumbers, type PhotoEdits } from './corrections'
import { toRect, type Box, type DetectedPipe } from './detection'

// ui-v2 tokens: accent / warn / ok (same colours as the viewer).
export const COLOR_OK = '#22d3ee'
export const COLOR_LOW = '#fbbf24' // low confidence, please review
export const COLOR_ADDED = '#4ade80' // added by the user

// Corrected boxes: model boxes minus the removed ones, then the user-added ones.
export function drawBoxes(ctx: CanvasRenderingContext2D, pipes: DetectedPipe[], lineWidth: number, edits?: PhotoEdits) {
  const stroke = (box: Box, color: string) => {
    const { x, y, w, h } = toRect(box)
    ctx.strokeStyle = color
    ctx.strokeRect(x, y, w, h)
  }
  ctx.lineWidth = lineWidth
  pipes.forEach((p, i) => {
    if (!edits?.removed.includes(i)) stroke(p.box, p.lowConfidence ? COLOR_LOW : COLOR_OK)
  })
  edits?.added.forEach((b) => stroke(b, COLOR_ADDED))
}

// Pipe numbers: white with a dark outline, readable on dark and on blue pipes (same in the viewer).
export const NUMBER_FILL = '#ffffff'
export const NUMBER_OUTLINE = '#0b1020'

// Where a pipe number goes and how big it is, in image pixels (viewer and PNG). x = middle, y = text baseline.
// Half the box height, or less when the digits (0.6 em each in the mono font) + outline would pass 90% of the width.
export function numberLabel(box: Box, n: number) {
  const { x, y, w, h } = toRect(box)
  const size = Math.min(h * 0.5, (w * 0.9) / (String(n).length * 0.6 + 0.2))
  return { x: x + w / 2, y: y + h / 2 + size * 0.35, size, outline: size * 0.2 }
}

function drawNumbers(ctx: CanvasRenderingContext2D, pipes: DetectedPipe[], edits?: PhotoEdits) {
  ctx.textAlign = 'center'
  ctx.lineJoin = 'round'
  ctx.strokeStyle = NUMBER_OUTLINE
  ctx.fillStyle = NUMBER_FILL
  const draw = (box: Box, n: number | null) => {
    if (n == null) return
    const { x, y, size, outline } = numberLabel(box, n)
    ctx.font = `700 ${size}px "Spline Sans Mono", monospace`
    ctx.lineWidth = outline
    ctx.strokeText(String(n), x, y)
    ctx.fillText(String(n), x, y)
  }
  const { model, added } = pipeNumbers(pipes, edits)
  pipes.forEach((p, i) => draw(p.box, model[i]))
  edits?.added.forEach((b, j) => draw(b, added[j]))
}

// The photo with the (corrected) boxes burned in, as a PNG. Pass the upload file: boxes are in its pixel space.
export async function renderAnnotatedPng(
  file: File,
  pipes: DetectedPipe[],
  edits?: PhotoEdits,
  showNumbers = false,
): Promise<Blob> {
  const bmp = await createImageBitmap(file)
  const canvas = document.createElement('canvas')
  canvas.width = bmp.width
  canvas.height = bmp.height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Canvas not supported')
  ctx.drawImage(bmp, 0, 0)
  bmp.close?.()
  drawBoxes(ctx, pipes, Math.max(2, Math.round(canvas.width / 400)), edits)
  if (showNumbers) drawNumbers(ctx, pipes, edits)
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error('PNG export failed'))), 'image/png'),
  )
}

export function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
