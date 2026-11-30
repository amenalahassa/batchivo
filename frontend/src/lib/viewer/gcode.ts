/**
 * A small G-code toolpath parser for the viewer (spec 004, research D5).
 *
 * Reads G0/G1 moves and G2/G3 arcs (flattened into short segments), absolute
 * and relative positioning (G90/G91), absolute and relative extrusion
 * (M82/M83), G92 resets, and layer changes (`;LAYER_CHANGE`, `; CHANGE_LAYER`,
 * or a new Z when the file has no markers). Only extruding moves are kept: a
 * travel move prints nothing, so it is not drawn.
 *
 * The output is one `Float32Array` of segments (six floats each: x1 y1 z1 x2
 * y2 z2, in the file's millimetres) ordered by layer, plus where each layer
 * starts, so the viewer draws layers 0..n with a single `drawRange`.
 *
 * Each segment also says what kind of extrusion it is, as the slicer marked it
 * (`; FEATURE: Support` in Bambu Studio / Orca, `;TYPE:SUPPORT` in Prusa and
 * Cura): walls, infill, supports, brim, skirt, prime tower, and the start
 * G-code's purge line (`Custom`). What the slicer did not mark is `''`.
 * Extrusion before the first layer marker (the purge line) belongs to layer 1,
 * so the layer count matches the slicer's.
 *
 * Each segment also says which object of the plate it prints, when the slicer
 * labels objects (`; start printing object, unique label id: N` in Bambu
 * Studio / Orca, `; printing object NAME` in PrusaSlicer, `;MESH:NAME` in
 * Cura), so a click on the plate can tell which object is under it.
 *
 * Pure and DOM-free: it runs in the parse worker and in unit tests.
 */

export interface GcodeHeader {
  printerModel?: string
  filamentType?: string
  nozzleDiameter?: string
}

export interface ToolpathLayer {
  /** Height of the layer, in mm. */
  z: number
  /** Index of the layer's first segment. */
  start: number
  /** Number of segments in the layer. */
  count: number
}

export interface Toolpath {
  /** Six floats per segment. */
  positions: Float32Array
  segmentCount: number
  layers: ToolpathLayer[]
  header: GcodeHeader
  /** True when segments were dropped to stay under the cap (FR-022). */
  reduced: boolean
  /** Per segment, an index into `featureNames`. */
  features: Uint8Array
  /** Feature names as the slicer wrote them, in order of first appearance. */
  featureNames: string[]
  /** Per segment, an index into `objectIds`; 0 is no object (purge line, prime tower…). */
  objects: Uint16Array
  /** Object labels as the slicer wrote them (an id or a name); `objectIds[0]` is `''`. */
  objectIds: string[]
}

export interface ParseOptions {
  /** Most segments to keep; beyond it every Nth segment is kept. */
  maxSegments?: number
}

/** Above this many segments the preview is reduced (research D6). */
export const MAX_SEGMENTS = 2_000_000

const ARC_STEP_MM = 1
const HEADER_KEYS: Record<string, keyof GcodeHeader> = {
  printer_model: 'printerModel',
  filament_type: 'filamentType',
  nozzle_diameter: 'nozzleDiameter',
}

/** A Float32Array that grows as segments are added, with each segment's feature. */
class Segments {
  data = new Float32Array(6 * 4096)
  kinds = new Uint8Array(4096)
  owners = new Uint16Array(4096)
  length = 0 // in segments
  feature = 0
  owner = 0

  push(x1: number, y1: number, z1: number, x2: number, y2: number, z2: number) {
    if ((this.length + 1) * 6 > this.data.length) {
      const next = new Float32Array(this.data.length * 2)
      next.set(this.data)
      this.data = next
      const kinds = new Uint8Array(this.kinds.length * 2)
      kinds.set(this.kinds)
      this.kinds = kinds
      const owners = new Uint16Array(this.owners.length * 2)
      owners.set(this.owners)
      this.owners = owners
    }
    this.kinds[this.length] = this.feature
    this.owners[this.length] = this.owner
    const o = this.length * 6
    this.data[o] = x1
    this.data[o + 1] = y1
    this.data[o + 2] = z1
    this.data[o + 3] = x2
    this.data[o + 4] = y2
    this.data[o + 5] = z2
    this.length += 1
  }
}

/** Read the header comments the slicer writes (`; key = value` or `; key: value`). */
export function parseHeader(text: string, scanChars = 200_000): GcodeHeader {
  const header: GcodeHeader = {}
  const head = text.length > scanChars * 2 ? text.slice(0, scanChars) + '\n' + text.slice(-scanChars) : text
  const re = /^;\s*(printer_model|filament_type|nozzle_diameter)\s*[=:]\s*(.+?)\s*$/gm
  for (const match of head.matchAll(re)) {
    const key = HEADER_KEYS[match[1]]
    if (header[key] === undefined) {
      // Multi-extruder files list one value per extruder: the first is the one used.
      header[key] = match[2].split(/[;,]/)[0].trim()
    }
  }
  return header
}

/** The feature a comment starts, if it is a feature marker. */
export function featureMarker(comment: string): string | null {
  const m = comment.match(/^\s*(?:FEATURE:|TYPE:)\s*(.+?)\s*$/i)
  return m ? m[1] : null
}

/**
 * The object a comment starts printing (its label), `''` when it stops one, or
 * null when the comment is not an object marker.
 */
export function objectMarker(comment: string): string | null {
  let m = comment.match(/^\s*start printing object, unique label id:\s*(\S+)/i)
  if (m) return m[1]
  if (/^\s*stop printing object\b/i.test(comment)) return ''
  m = comment.match(/^\s*printing object\s+(.+?)\s*$/i)
  if (m) return m[1]
  m = comment.match(/^\s*MESH:\s*(.+?)\s*$/)
  if (m) return m[1] === 'NONMESH' ? '' : m[1]
  return null
}

function words(line: string): Map<string, number> {
  const out = new Map<string, number>()
  const re = /([A-Z])\s*(-?\d*\.?\d+(?:e-?\d+)?)/gi
  for (const m of line.matchAll(re)) out.set(m[1].toUpperCase(), Number(m[2]))
  return out
}

export function parseGcode(text: string, options: ParseOptions = {}): Toolpath {
  const maxSegments = options.maxSegments ?? MAX_SEGMENTS
  const segments = new Segments()
  const layerStarts: { z: number; start: number }[] = []

  let x = 0
  let y = 0
  let z = 0
  let e = 0
  let absolute = true
  let absoluteE = true
  let markersSeen = false
  let pendingLayer = false
  let layerZ: number | null = null
  // Layers opened before the first layer marker: the start G-code's purge line.
  let preludeLayers = 0
  const featureNames: string[] = ['']
  const featureIndex = new Map<string, number>([['', 0]])
  const objectIds: string[] = ['']
  const objectIndex = new Map<string, number>([['', 0]])

  const startLayerIfNeeded = () => {
    if (pendingLayer || layerZ === null || (!markersSeen && z !== layerZ)) {
      const last = layerStarts[layerStarts.length - 1]
      if (last && last.start === segments.length) {
        last.z = z // an empty layer: reuse it
      } else {
        layerStarts.push({ z, start: segments.length })
        if (!markersSeen) preludeLayers += 1
      }
      layerZ = z
      pendingLayer = false
    }
  }

  const lines = text.split('\n')
  for (const raw of lines) {
    const commentAt = raw.indexOf(';')
    if (commentAt >= 0) {
      const text = raw.slice(commentAt + 1).trim()
      const comment = text.toUpperCase()
      if (comment === 'LAYER_CHANGE' || comment === 'CHANGE_LAYER') {
        markersSeen = true
        pendingLayer = true
      } else {
        const name = featureMarker(text)
        if (name !== null) {
          let index = featureIndex.get(name)
          if (index === undefined && featureNames.length < 255) {
            index = featureNames.length
            featureNames.push(name)
            featureIndex.set(name, index)
          }
          segments.feature = index ?? 0
        }
        const label = objectMarker(text)
        if (label !== null) {
          let index = objectIndex.get(label)
          if (index === undefined && objectIds.length < 65535) {
            index = objectIds.length
            objectIds.push(label)
            objectIndex.set(label, index)
          }
          segments.owner = index ?? 0
        }
      }
    }
    const code = (commentAt >= 0 ? raw.slice(0, commentAt) : raw).trim()
    if (!code) continue
    const head = code.split(/\s+/, 1)[0].toUpperCase()

    switch (head) {
      case 'G90':
        absolute = true
        absoluteE = true
        continue
      case 'G91':
        absolute = false
        absoluteE = false
        continue
      case 'M82':
        absoluteE = true
        continue
      case 'M83':
        absoluteE = false
        continue
      case 'G92': {
        const w = words(code.slice(3))
        if (w.has('X')) x = w.get('X')!
        if (w.has('Y')) y = w.get('Y')!
        if (w.has('Z')) z = w.get('Z')!
        if (w.has('E')) e = w.get('E')!
        continue
      }
    }

    const isLine = head === 'G0' || head === 'G1' || head === 'G00' || head === 'G01'
    const isArc = head === 'G2' || head === 'G3' || head === 'G02' || head === 'G03'
    if (!isLine && !isArc) continue

    const w = words(code.slice(head.length))
    const nx = w.has('X') ? (absolute ? w.get('X')! : x + w.get('X')!) : x
    const ny = w.has('Y') ? (absolute ? w.get('Y')! : y + w.get('Y')!) : y
    const nz = w.has('Z') ? (absolute ? w.get('Z')! : z + w.get('Z')!) : z
    let extrudes = false
    if (w.has('E')) {
      const value = w.get('E')!
      const delta = absoluteE ? value - e : value
      e = absoluteE ? value : e + value
      extrudes = delta > 0
    }
    const moves = nx !== x || ny !== y

    if (extrudes && moves) {
      z = nz
      startLayerIfNeeded()
      if (isArc && (w.has('I') || w.has('J'))) {
        flattenArc(segments, x, y, nx, ny, z, w.get('I') ?? 0, w.get('J') ?? 0, head.endsWith('2'))
      } else {
        segments.push(x, y, z, nx, ny, z)
      }
    }
    x = nx
    y = ny
    z = nz
  }

  // The purge line drawn before the first layer marker prints with layer 1.
  if (markersSeen && preludeLayers > 0 && layerStarts.length > preludeLayers) {
    layerStarts.splice(0, preludeLayers + 1, { ...layerStarts[preludeLayers], start: 0 })
  }
  const layers: ToolpathLayer[] = layerStarts.map((l, i) => ({
    z: l.z,
    start: l.start,
    count: (layerStarts[i + 1]?.start ?? segments.length) - l.start,
  }))
  const full: Toolpath = {
    positions: segments.data.subarray(0, segments.length * 6),
    segmentCount: segments.length,
    layers: layers.filter((l) => l.count > 0),
    header: parseHeader(text),
    reduced: false,
    features: segments.kinds.subarray(0, segments.length),
    featureNames,
    objects: segments.owners.subarray(0, segments.length),
    objectIds,
  }
  return full.segmentCount > maxSegments ? decimate(full, maxSegments) : full
}

/** Flatten an arc from (x1, y1) to (x2, y2) around (x1 + i, y1 + j). */
function flattenArc(
  out: Segments,
  x1: number,
  y1: number,
  x2: number,
  y2: number,
  z: number,
  i: number,
  j: number,
  clockwise: boolean
) {
  const cx = x1 + i
  const cy = y1 + j
  const r = Math.hypot(i, j)
  const a1 = Math.atan2(y1 - cy, x1 - cx)
  let a2 = Math.atan2(y2 - cy, x2 - cx)
  if (clockwise && a2 >= a1) a2 -= 2 * Math.PI
  if (!clockwise && a2 <= a1) a2 += 2 * Math.PI
  const sweep = a2 - a1
  const steps = Math.max(2, Math.ceil((Math.abs(sweep) * r) / ARC_STEP_MM))
  let px = x1
  let py = y1
  for (let s = 1; s <= steps; s++) {
    const a = a1 + (sweep * s) / steps
    const qx = s === steps ? x2 : cx + r * Math.cos(a)
    const qy = s === steps ? y2 : cy + r * Math.sin(a)
    out.push(px, py, z, qx, qy, z)
    px = qx
    py = qy
  }
}

/** Keep every Nth segment so the total stays under `max`, layer by layer. */
export function decimate(path: Toolpath, max: number): Toolpath {
  const step = Math.ceil(path.segmentCount / max)
  const positions = new Float32Array(Math.ceil(path.segmentCount / step) * 6 + path.layers.length * 6)
  const features = new Uint8Array(positions.length / 6)
  const objects = new Uint16Array(positions.length / 6)
  let n = 0
  const layers: ToolpathLayer[] = []
  for (const layer of path.layers) {
    const start = n
    for (let s = layer.start; s < layer.start + layer.count; s += step) {
      positions.set(path.positions.subarray(s * 6, s * 6 + 6), n * 6)
      features[n] = path.features[s]
      objects[n] = path.objects[s]
      n += 1
    }
    layers.push({ z: layer.z, start, count: n - start })
  }
  return {
    ...path,
    positions: positions.subarray(0, n * 6),
    features: features.subarray(0, n),
    objects: objects.subarray(0, n),
    segmentCount: n,
    layers,
    reduced: true,
  }
}

/** Bounding box of a toolpath, in mm. */
export function toolpathBounds(path: Toolpath): { min: [number, number, number]; max: [number, number, number] } {
  const min: [number, number, number] = [Infinity, Infinity, Infinity]
  const max: [number, number, number] = [-Infinity, -Infinity, -Infinity]
  const p = path.positions
  for (let i = 0; i < p.length; i += 3) {
    for (let k = 0; k < 3; k++) {
      if (p[i + k] < min[k]) min[k] = p[i + k]
      if (p[i + k] > max[k]) max[k] = p[i + k]
    }
  }
  return { min, max }
}

/**
 * What ToolpathView draws for a chosen layer, in vertices (two per segment):
 * every layer below it faint, the layer itself bright (FR-019).
 */
export function layerDrawRanges(
  path: Pick<Toolpath, 'layers'>,
  layer: number
): { below: [number, number]; top: [number, number] } {
  const current = path.layers[layer]
  if (!current) return { below: [0, 0], top: [0, 0] }
  return { below: [0, current.start * 2], top: [current.start * 2, current.count * 2] }
}

/** The segments of one feature, still ordered by layer. */
export interface FeaturePath {
  /** Index into the toolpath's `featureNames`. */
  feature: number
  name: string
  /** Six floats per segment. */
  positions: Float32Array
  /** Where each toolpath layer starts in `positions`, in segments; one more entry than layers. */
  starts: Uint32Array
}

/**
 * Split a toolpath by feature so each kind of extrusion can be coloured and
 * hidden on its own, keeping layer order (a feature's layer L is drawn with
 * `featureDrawRanges`).
 */
export function splitByFeature(path: Toolpath): FeaturePath[] {
  const counts = new Uint32Array(path.featureNames.length)
  for (const layer of path.layers) {
    for (let s = layer.start; s < layer.start + layer.count; s++) counts[path.features[s]] += 1
  }
  const out: FeaturePath[] = []
  const byFeature = new Map<number, FeaturePath & { n: number }>()
  path.featureNames.forEach((name, feature) => {
    if (counts[feature] === 0) return
    const entry = {
      feature,
      name,
      positions: new Float32Array(counts[feature] * 6),
      starts: new Uint32Array(path.layers.length + 1),
      n: 0,
    }
    byFeature.set(feature, entry)
    out.push(entry)
  })
  path.layers.forEach((layer, l) => {
    for (const entry of byFeature.values()) entry.starts[l] = entry.n
    for (let s = layer.start; s < layer.start + layer.count; s++) {
      const entry = byFeature.get(path.features[s])!
      entry.positions.set(path.positions.subarray(s * 6, s * 6 + 6), entry.n * 6)
      entry.n += 1
    }
  })
  for (const entry of byFeature.values()) entry.starts[path.layers.length] = entry.n
  return out.map(({ feature, name, positions, starts }) => ({ feature, name, positions, starts }))
}

/** `layerDrawRanges` for one feature: its layers below `layer` faint, `layer` itself bright. */
export function featureDrawRanges(
  path: Pick<FeaturePath, 'starts'>,
  layer: number
): { below: [number, number]; top: [number, number] } {
  if (layer < 0 || layer + 1 >= path.starts.length) return { below: [0, 0], top: [0, 0] }
  const start = path.starts[layer]
  return { below: [0, start * 2], top: [start * 2, (path.starts[layer + 1] - start) * 2] }
}
