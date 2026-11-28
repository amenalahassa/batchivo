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
  Severity,
} from '@/types/preflightReview'

const SEVERITY_RANK: Record<Severity, number> = { blocking: 0, high: 1, medium: 2, low: 3, info: 4 }

export const KIND_ORDER: ItemKind[] = ['finding', 'suggestion', 'question']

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
    if (anchor.part_key) {
      const part = parts.get(anchor.part_key)
      return part ? part.label : anchor.part_key
    }
    const ref = findPlate(review, anchor.plate_key)
    const base = ref ? `${ref.file.label}, plaque ${ref.plate.plate_index}` : (anchor.plate_key ?? '')
    const detail = [anchor.object_name, anchor.layer ? `couche ${anchor.layer}` : null].filter(Boolean)
    return detail.length ? `${base} (${detail.join(', ')})` : base
  }
}
