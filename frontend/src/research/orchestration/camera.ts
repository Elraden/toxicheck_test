type Camera = Pick<MediaDeviceInfo, 'deviceId' | 'label'>
type Controls = MediaTrackCapabilities & {
  focusMode?: string[]
  zoom?: { min: number; max: number; step?: number }
}

export function mainLens(devices: Camera[]) {
  // A virtual group or an opaque camera number is not evidence of focal length.
  const rear = devices.filter(({ label, deviceId }) =>
    deviceId && /back|rear|environment|задн|основн|тылов/i.test(label) &&
    !/front|передн|фронт|ultra|сверх|macro|макро|tele|теле|depth|глубин|dual|двойн|тройн|triple|0[.,][56]/i.test(label))
  return rear.find(d => /main|primary|основн|\b1[×xх]/i.test(d.label)) ??
    rear.find(d => /^(back|rear) camera$|^задняя камера$|wide angle|широкоугольн/i.test(d.label.trim())) ??
    (rear.length === 1 ? rear[0] : undefined)
}

export async function cameras() {
  try {
    return (await navigator.mediaDevices.enumerateDevices())
      .filter(d => d.kind === 'videoinput' && d.deviceId)
  } catch {
    return []
  }
}

export async function openCamera(preferred: string, cancelled: () => boolean, preferredZoom = 1) {
  const request = (id?: string) => navigator.mediaDevices.getUserMedia({
    audio: false,
    video: {
      ...(id ? {deviceId: {exact: id}} : {facingMode: {ideal: 'environment'}}),
      width: {ideal: 2560}, height: {ideal: 1440}
    }
  })
  const before = await cameras()
  if (cancelled()) throw new DOMException('Отменено', 'AbortError')
  const id = preferred || mainLens(before)?.deviceId
  let media: MediaStream | undefined
  try {
    try {
      media = await request(id)
    } catch (e) {
      if (preferred || !id || cancelled() || !(e instanceof DOMException) ||
          !['NotFoundError','OverconstrainedError'].includes(e.name)) throw e
      media = await request()
    }
    const devices = await cameras()
    // Labels frequently appear only after permission. Resolve the lens before
    // either decoder is attached, never while an experiment is scanning.
    const main = !id && mainLens(devices)
    const current = media.getVideoTracks()[0]?.getSettings().deviceId
    if (main && current && current !== main.deviceId && !cancelled()) {
      media.getTracks().forEach(t => t.stop())
      try {
        media = await request(main.deviceId)
      } catch (e) {
        if (cancelled() || (e instanceof DOMException && e.name === 'NotAllowedError')) throw e
        media = await request()
      }
    }
    if (cancelled()) throw new DOMException('Отменено', 'AbortError')
    const track = media.getVideoTracks()[0]!
    const caps: Controls = track.getCapabilities?.() ?? {}
    const zoom = caps.zoom && caps.zoom.max > caps.zoom.min ? caps.zoom : undefined
    const focus = caps.focusMode?.includes('continuous') ?? false
    const initial = zoom ? Math.min(zoom.max, Math.max(zoom.min, preferredZoom)) : undefined
    let continuous = false
    if (focus || zoom) {
      try {
        await tune(track, focus, initial)
        continuous = focus && (track.getSettings() as {focusMode?: string}).focusMode === 'continuous'
      } catch {
        // Optional hardware controls must not prevent capture.
      }
    }
    if (cancelled()) throw new DOMException('Отменено', 'AbortError')
    return {media, devices, track, continuous, zoom, focus}
  } catch (e) {
    media?.getTracks().forEach(t => t.stop())
    throw e
  }
}

export function tune(track: MediaStreamTrack, focus: boolean, zoom?: number) {
  const advanced = []
  if (focus) advanced.push({focusMode:'continuous'})
  if (zoom !== undefined) advanced.push({zoom})
  return track.applyConstraints({advanced} as MediaTrackConstraints)
}
