/**
 * Pure helpers of the Preflight review screens (spec 012): which items sit on
 * which part or plate, the worst severity on a part, counts and plate lookups.
 * Nothing here recomputes a figure the API gives.
 */
import type {
  ItemKind,
  ReviewAnchor,
  ReviewDetail,
  ReviewItem,
  ReviewPlate,
  ReviewSliceFile,
  ReviewVideo,
  Severity,
  SimResults,
} from '@/types/preflightReview'

import { SCENARIO_ORDER, formatTime, scenarioText } from './reviewText'
import { resolveCode } from './reviewCodes'

const SEVERITY_RANK: Record<Severity, number> = { blocking: 0, high: 1, medium: 2, low: 3, info: 4 }

export const KIND_ORDER: ItemKind[] = ['finding', 'suggestion', 'question', 'note']

export function itemsOfKind(items: ReviewItem[], kind: ItemKind): ReviewItem[] {
  return items.filter((i) => i.kind === kind).sort((a, b) => a.sort_order - b.sort_order || a.number - b.number)
}

export function itemTouchesPart(item: ReviewItem, partKey: string): boolean {
  return item.anchors.some((a) => a.part_key === partKey)
}

export function itemTouchesPlate(item: ReviewItem, plateKey: string): boolean {
  return item.anchors.some((a) => a.plate_key === plateKey)
}

/** Parts an item is anchored on, in anchor order, without repeats. */
export function partKeysOf(item: ReviewItem | null | undefined): string[] {
  if (!item) return []
  return [...new Set(item.anchors.map((a) => a.part_key).filter((k): k is string => Boolean(k)))]
}

export function plateKeysOf(item: ReviewItem | null | undefined): string[] {
  if (!item) return []
  return [...new Set(item.anchors.map((a) => a.plate_key).filter((k): k is string => Boolean(k)))]
}

/** The worst severity of the open items on a part, for its colour. */
export function worstSeverityOnPart(items: ReviewItem[], partKey: string): Severity | null {
  let worst: Severity | null = null
  for (const item of items) {
    if (item.status !== 'open' || !item.severity || !itemTouchesPart(item, partKey)) continue
    if (worst === null || SEVERITY_RANK[item.severity] < SEVERITY_RANK[worst]) worst = item.severity
  }
  return worst
}

export function countOn(items: ReviewItem[], test: (item: ReviewItem) => boolean): number {
  return items.filter(test).length
}

export interface PinAnchor {
  item: ReviewItem
  anchor: ReviewAnchor & { position: [number, number, number] }
}

/** Point anchors on the given parts: what the 3D view pins. */
export function pointAnchors(items: ReviewItem[], partKeys: Set<string>): PinAnchor[] {
  const pins: PinAnchor[] = []
  for (const item of items) {
    for (const anchor of item.anchors) {
      if (anchor.part_key && anchor.position && partKeys.has(anchor.part_key)) {
        pins.push({ item, anchor: anchor as PinAnchor['anchor'] })
      }
    }
  }
  return pins
}

export interface PlateRef {
  file: ReviewSliceFile
  plate: ReviewPlate
}

export function allPlates(review: Pick<ReviewDetail, 'slice_files'>): PlateRef[] {
  return review.slice_files.flatMap((file) => file.plates.map((plate) => ({ file, plate })))
}

export function findPlate(review: Pick<ReviewDetail, 'slice_files'>, key: string | null): PlateRef | null {
  if (!key) return null
  return allPlates(review).find((p) => p.plate.key === key) ?? null
}

/** Object names an item points at on one plate. */
export function objectsOnPlate(item: ReviewItem | null | undefined, plateKey: string): Set<string> {
  const names = new Set<string>()
  for (const anchor of item?.anchors ?? []) {
    if (anchor.plate_key === plateKey && anchor.object_name) names.add(anchor.object_name)
  }
  return names
}

/**
 * The object of a plate under a point of the bed: the smallest footprint holding
 * it, so a small coupon placed inside a large part's bounding box is found.
 */
export function objectAt<T extends { name: string; bbox: [number, number, number, number] }>(
  objects: T[],
  x: number,
  y: number
): T | null {
  let best: T | null = null
  let bestArea = Infinity
  for (const object of objects) {
    const [x0, y0, x1, y1] = object.bbox
    if (x < x0 || x > x1 || y < y0 || y > y1) continue
    const area = (x1 - x0) * (y1 - y0)
    if (area < bestArea) {
      best = object
      bestArea = area
    }
  }
  return best
}

/**
 * Where an item's pin sits on a plate: the point clicked when the note was made,
 * else the centre of the first object it names; null when it names neither.
 */
export function pinOnPlate(
  item: ReviewItem,
  plate: Pick<ReviewPlate, 'key' | 'objects'>
): [number, number, number] | null {
  let fallback: [number, number, number] | null = null
  for (const anchor of item.anchors) {
    if (anchor.plate_key !== plate.key) continue
    if (anchor.position && anchor.position.length === 3) return anchor.position
    if (!fallback && anchor.object_name) {
      const object = plate.objects.find((o) => o.name === anchor.object_name)
      if (object) {
        const [x0, y0, x1, y1] = object.bbox
        fallback = [(x0 + x1) / 2, (y0 + y1) / 2, 1]
      }
    }
  }
  return fallback
}

/** The layer an item points at on a plate, if any (1-based, as the slicer counts). */
export function layerOnPlate(item: ReviewItem | null | undefined, plateKey: string): number | null {
  for (const anchor of item?.anchors ?? []) {
    if (anchor.plate_key === plateKey && anchor.layer) return anchor.layer
  }
  return null
}

/** Union of the bounding boxes given, or null when there is none. */
export function unionBounds(
  boxes: { min: [number, number, number]; max: [number, number, number] }[]
): { min: [number, number, number]; max: [number, number, number] } | null {
  if (boxes.length === 0) return null
  const min: [number, number, number] = [Infinity, Infinity, Infinity]
  const max: [number, number, number] = [-Infinity, -Infinity, -Infinity]
  for (const box of boxes) {
    for (let i = 0; i < 3; i++) {
      min[i] = Math.min(min[i], box.min[i])
      max[i] = Math.max(max[i], box.max[i])
    }
  }
  return { min, max }
}

/** Findings a suggestion answers, by number, as they exist in the review. */
export function answeredFindings(items: ReviewItem[], suggestion: ReviewItem): ReviewItem[] {
  return suggestion.answers
    .map((n) => items.find((i) => i.kind === 'finding' && i.number === n))
    .filter((i): i is ReviewItem => Boolean(i))
}

/** How an anchor is named on screen: the part's label, or the plate (and object, layer). */
export function placeLabelFor(review: ReviewDetail) {
  const parts = new Map(review.parts.map((p) => [p.key, p]))
  return (anchor: ReviewAnchor): string => {
    if (anchor.sketch_entry_id) {
      const sketch = review.sketches?.find((s) => s.id === anchor.sketch_entry_id)
      const name = sketch ? `Croquis « ${sketch.label} »` : 'Croquis'
      return anchor.code ? `${name} · ${anchor.code}` : name
    }
    if (anchor.code && anchor.part_key) {
      const part = parts.get(anchor.part_key)
      const resolved = resolveCode(review, anchor.code)
      if (part && anchor.code !== part.code) return resolved?.title ?? anchor.code
    }
    if (!anchor.part_key && !anchor.plate_key && !anchor.video_key && anchor.code) {
      return resolveCode(review, anchor.code)?.title ?? anchor.code
    }
    if (anchor.part_key) {
      const part = parts.get(anchor.part_key)
      return part ? (part.code ? `${part.code} · ${part.label}` : part.label) : anchor.part_key
    }
    if (anchor.video_key) {
      const video = review.videos?.find((v) => v.key === anchor.video_key)
      const name = video ? videoTitle(video) : anchor.video_key
      return anchor.time_s != null ? `${name} à ${formatTime(anchor.time_s)}` : name
    }
    const ref = findPlate(review, anchor.plate_key)
    const base = ref ? `${ref.file.label}, plaque ${ref.plate.plate_index}` : (anchor.plate_key ?? '')
    const detail = [anchor.object_name, anchor.layer ? `couche ${anchor.layer}` : null, anchor.code].filter(
      Boolean
    )
    return detail.length ? `${base} (${detail.join(', ')})` : base
  }
}

// ------------------------------------------------------------ sketches (015)

export function itemTouchesSketch(item: ReviewItem, sketchId: string): boolean {
  return item.anchors.some((a) => a.sketch_entry_id === sketchId)
}

/** Points of items on a sketch, [x, y] in 0–1 of the image. */
export function sketchPins(items: ReviewItem[], sketchId: string): { item: ReviewItem; x: number; y: number }[] {
  const pins: { item: ReviewItem; x: number; y: number }[] = []
  for (const item of items) {
    for (const a of item.anchors) {
      const p = a.position as number[] | null
      if (a.sketch_entry_id === sketchId && p && p.length === 2) pins.push({ item, x: p[0], y: p[1] })
    }
  }
  return pins
}

// ------------------------------------------------------------ simulation (013)

export function itemTouchesVideo(item: ReviewItem, videoKey: string): boolean {
  return item.anchors.some((a) => a.video_key === videoKey)
}

export function videoKeysOf(item: ReviewItem | null | undefined): string[] {
  if (!item) return []
  return [...new Set(item.anchors.map((a) => a.video_key).filter((k): k is string => Boolean(k)))]
}

/** The first moment an item points at in a video, if any. */
export function timeOnVideo(item: ReviewItem | null | undefined, videoKey: string): number | null {
  for (const anchor of item?.anchors ?? []) {
    if (anchor.video_key === videoKey && anchor.time_s != null) return anchor.time_s
  }
  return null
}

export interface VideoMarker {
  item: ReviewItem
  time: number
}

/** Timeline markers of a video: every timed anchor on it, in time order. */
export function videoMarkers(items: ReviewItem[], videoKey: string): VideoMarker[] {
  const markers: VideoMarker[] = []
  for (const item of items) {
    for (const anchor of item.anchors) {
      if (anchor.video_key === videoKey && anchor.time_s != null) {
        markers.push({ item, time: anchor.time_s })
      }
    }
  }
  return markers.sort((a, b) => a.time - b.time)
}

function scenarioRank(video: ReviewVideo): number {
  const i = SCENARIO_ORDER.indexOf(video.scenario ?? '')
  return i === -1 ? SCENARIO_ORDER.length : i
}

export interface VariantGroup {
  variant: string
  label: string
  videos: ReviewVideo[]
}

/** Videos grouped by variant (in upload order), each in scenario order. */
export function videosByVariant(videos: ReviewVideo[]): VariantGroup[] {
  const groups = new Map<string, VariantGroup>()
  const sorted = [...videos].sort((a, b) => a.sort_order - b.sort_order || a.key.localeCompare(b.key))
  for (const video of sorted) {
    const variant = video.variant ?? ''
    if (!groups.has(variant)) {
      groups.set(variant, { variant, label: video.variant_label || video.variant || 'Simulation', videos: [] })
    }
    groups.get(variant)!.videos.push(video)
  }
  for (const group of groups.values()) {
    group.videos.sort((a, b) => scenarioRank(a) - scenarioRank(b) || a.sort_order - b.sort_order)
  }
  return [...groups.values()]
}

/** The largest pivot peaks of a scenario, as recorded (largest first). */
export function topPivots(results: SimResults, n = 3): { name: string; value: number }[] {
  return Object.entries(results.pivot_peak_n ?? {})
    .filter(([, value]) => typeof value === 'number' && Number.isFinite(value))
    .map(([name, value]) => ({ name, value }))
    .sort((a, b) => b.value - a.value)
    .slice(0, n)
}

/** "Porter · tel que modélisé": a video's scenario and variant. */
export function videoTitle(video: ReviewVideo): string {
  const scenario = scenarioText(video.scenario, video.label)
  const variant = video.variant_label || video.variant
  return variant ? `${scenario} · ${variant}` : scenario
}

/** What a review took over from the previous one and still shows unchanged. */
export interface CarriedCounts {
  parts: number
  sliceFiles: number
  videos: number
}

export function carriedCounts(review: ReviewDetail): CarriedCounts {
  return {
    parts: review.parts.filter((p) => p.carried).length,
    sliceFiles: review.slice_files.filter((s) => s.carried).length,
    videos: (review.videos ?? []).filter((v) => v.carried).length,
  }
}

/** "Repris sans changement : 3 pièces, 29 fichiers tranchés et 4 vidéos", or null. */
export function carriedText({ parts, sliceFiles, videos }: CarriedCounts): string | null {
  const plural = (n: number, one: string, many: string) => `${n} ${n > 1 ? many : one}`
  const bits = [
    parts > 0 && plural(parts, 'pièce', 'pièces'),
    sliceFiles > 0 && plural(sliceFiles, 'fichier tranché', 'fichiers tranchés'),
    videos > 0 && plural(videos, 'vidéo', 'vidéos'),
  ].filter((b): b is string => Boolean(b))
  if (bits.length === 0) return null
  const list = bits.length === 1 ? bits[0] : `${bits.slice(0, -1).join(', ')} et ${bits[bits.length - 1]}`
  return `Repris sans changement : ${list}`
}
