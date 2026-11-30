/**
 * Which object of a sliced plate is under a click (spec 012, US3).
 *
 * The slicer lists a plate's objects with their footprint (`plate_N.json`) and
 * labels the G-code it prints for each (`Toolpath.objects`), but the labels are
 * ids that do not appear in the list. Each label is matched to the listed
 * object whose footprint best overlaps the label's own toolpaths; a click then
 * picks the object whose toolpaths pass nearest, which footprints alone cannot
 * do when they overlap (a long part laid diagonally covers its neighbours).
 */
import type { Toolpath } from './gcode'

type Box = [number, number, number, number]

interface Footprint {
  name: string
  bbox: Box
}

/** XY extent of each object label's toolpaths, by index into `objectIds`. */
export function labelBoxes(path: Pick<Toolpath, 'positions' | 'objects' | 'objectIds'>): (Box | null)[] {
  const boxes: (Box | null)[] = path.objectIds.map(() => null)
  for (let s = 0; s < path.objects.length; s++) {
    const label = path.objects[s]
    if (label === 0) continue
    const o = s * 6
    const box = (boxes[label] ??= [Infinity, Infinity, -Infinity, -Infinity])
    for (const k of [0, 3]) {
      const x = path.positions[o + k]
      const y = path.positions[o + k + 1]
      if (x < box[0]) box[0] = x
      if (y < box[1]) box[1] = y
      if (x > box[2]) box[2] = x
      if (y > box[3]) box[3] = y
    }
  }
  return boxes
}

function overlap(a: Box, b: Box): number {
  const w = Math.min(a[2], b[2]) - Math.max(a[0], b[0])
  const h = Math.min(a[3], b[3]) - Math.max(a[1], b[1])
  if (w <= 0 || h <= 0) return 0
  const inter = w * h
  const area = (box: Box) => Math.max(0, box[2] - box[0]) * Math.max(0, box[3] - box[1])
  return inter / (area(a) + area(b) - inter)
}

/**
 * The listed object name of each object label: the label itself when it is a
 * listed name (PrusaSlicer, Cura), else the footprint overlapping its toolpaths
 * best (at least half), each footprint taken once.
 */
export function labelNames(
  path: Pick<Toolpath, 'positions' | 'objects' | 'objectIds'>,
  objects: Footprint[]
): (string | null)[] {
  const names: (string | null)[] = path.objectIds.map(() => null)
  const listed = new Set(objects.map((o) => o.name))
  const boxes = labelBoxes(path)
  const pairs: { label: number; object: number; score: number }[] = []
  path.objectIds.forEach((id, label) => {
    if (label === 0) return
    if (listed.has(id)) {
      names[label] = id
      return
    }
    const box = boxes[label]
    if (!box) return
    objects.forEach((object, index) => {
      const score = overlap(box, object.bbox)
      if (score >= 0.5) pairs.push({ label, object: index, score })
    })
  })
  const taken = new Set<number>()
  for (const pair of pairs.sort((a, b) => b.score - a.score)) {
    if (names[pair.label] !== null || taken.has(pair.object)) continue
    names[pair.label] = objects[pair.object].name
    taken.add(pair.object)
  }
  return names
}

function segmentDistance(p: Float32Array, o: number, x: number, y: number): number {
  const ax = p[o]
  const ay = p[o + 1]
  const dx = p[o + 3] - ax
  const dy = p[o + 4] - ay
  const length2 = dx * dx + dy * dy
  const t = length2 > 0 ? Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / length2)) : 0
  return Math.hypot(ax + t * dx - x, ay + t * dy - y)
}

/**
 * The object label printed nearest (x, y), within `radius` mm: on the layer
 * shown first, else on the layers below it; 0 when nothing labelled is near.
 */
export function labelNear(
  path: Pick<Toolpath, 'positions' | 'objects' | 'layers'>,
  layer: number,
  x: number,
  y: number,
  radius = 3
): number {
  const nearest = (from: number, to: number) => {
    let best = 0
    let bestDistance = radius
    for (let s = from; s < to; s++) {
      const label = path.objects[s]
      if (label === 0) continue
      const d = segmentDistance(path.positions, s * 6, x, y)
      if (d <= bestDistance) {
        best = label
        bestDistance = d
      }
    }
    return best
  }
  const current = path.layers[layer]
  if (!current) return 0
  return nearest(current.start, current.start + current.count) || nearest(0, current.start)
}
