import { BrowserMultiFormatReader } from '@zxing/browser'
import { BarcodeFormat, DecodeHintType, NotFoundException, FormatException, ChecksumException } from '@zxing/library'

// A video element can change its intrinsic dimensions while the same track
// stays alive. Size each sample from the video, independently of the OCR crop.
export function scanBarcode(video: HTMLVideoElement, found: (code: string) => void, failed: () => void) {
  const hints = new Map()
  hints.set(DecodeHintType.POSSIBLE_FORMATS, [
    BarcodeFormat.EAN_13, BarcodeFormat.EAN_8, BarcodeFormat.UPC_A, BarcodeFormat.UPC_E,
  ])
  const reader = new BrowserMultiFormatReader(hints)
  const canvas = document.createElement('canvas')
  const ctx = canvas.getContext('2d', {willReadFrequently: true})
  let sideways = false
  let timer: ReturnType<typeof setTimeout>

  function sample() {
    if (!ctx) return failed()
    const {videoWidth: w, videoHeight: h} = video
    if (video.readyState >= 2 && w && h) {
      // Alternate both reading axes without decoding two full frames per tick.
      const scale = Math.min(1, 1600 / Math.max(w, h))
      const width = Math.round((sideways ? h : w) * scale)
      const height = Math.round((sideways ? w : h) * scale)
      if (canvas.width !== width) canvas.width = width
      if (canvas.height !== height) canvas.height = height
      if (sideways) ctx.setTransform(0, height / w, -width / h, 0, width, 0)
      else ctx.setTransform(width / w, 0, 0, height / h, 0, 0)
      sideways = !sideways
      let code: string | undefined
      try {
        ctx.drawImage(video, 0, 0, w, h)
        code = reader.decodeFromCanvas(canvas).getText()
      } catch (e) {
        if (!(e instanceof NotFoundException || e instanceof FormatException ||
              e instanceof ChecksumException || (e instanceof DOMException && e.name === 'InvalidStateError'))) {
          return failed()
        }
      }
      if (code) return found(code)
    }
    timer = setTimeout(sample, 125)
  }
  timer = setTimeout(sample, 0)
  return () => clearTimeout(timer)
}
