/**
 * Preflight visual reviews (spec 012), mirroring `backend/app/schemas/preflight_review.py`.
 */

export type Vector3 = [number, number, number]
export type PartKind = 'unit' | 'part'
export type Placement = 'assembly' | 'standalone'
export type ItemKind = 'finding' | 'suggestion' | 'question'
export type Severity = 'blocking' | 'high' | 'medium' | 'low' | 'info'
export type ItemStatus = 'open' | 'accepted' | 'rejected'

export interface PersonRef {
  id: string
  name: string
}

export interface ReviewPart {
  id: string
  key: string
  label: string
  kind: PartKind
  placement: Placement
  members: string[]
  figures: Record<string, unknown>
  sort_order: number
  has_file: boolean
  original_filename: string | null
  file_size: number | null
}

export interface PlateObject {
  name: string
  /** Footprint on the bed: [x0, y0, x1, y1] in mm. */
  bbox: [number, number, number, number]
  area_mm2?: number | null
}

export interface PlateWarning {
  msg: string
  level: number | null
  code: string | null
}

export interface ReviewPlate {
  id: string
  key: string
  plate_index: number
  print_time_s: number | null
  weight_g: number | null
  support_used: boolean | null
  layer_count: number | null
  max_z_mm: number | null
  warnings: PlateWarning[]
  objects: PlateObject[]
  has_image: boolean
}

export interface ReviewSliceFile {
  id: string
  key: string
  label: string
  variant: string | null
  slicer: string | null
  sort_order: number
  original_filename: string | null
  file_size: number
  plates: ReviewPlate[]
}

export interface ReviewAnchor {
  id: string
  part_key: string | null
  plate_key: string | null
  position: Vector3 | null
  normal: Vector3 | null
  object_name: string | null
  layer: number | null
  label: string | null
}

export interface ReviewEvent {
  id: string
  item_id: string
  kind: 'comment' | 'decision'
  body: string | null
  status_from: ItemStatus | null
  status_to: ItemStatus | null
  author: PersonRef | null
  source: 'app' | 'agent'
  created_at: string
}

export interface ReviewItem {
  id: string
  kind: ItemKind
  number: number
  title: string
  body: string | null
  severity: Severity | null
  rule_ids: string[]
  measured_value: string | null
  answers: number[]
  status: ItemStatus
  status_at: string | null
  status_by: PersonRef | null
  sort_order: number
  anchors: ReviewAnchor[]
  events: ReviewEvent[]
}

export interface StatusCounts {
  open: number
  accepted: number
  rejected: number
}

export interface ReviewSummary {
  id: string
  title: string
  idea_id: string | null
  model_id: string | null
  source_label: string | null
  summary: string | null
  created_by: PersonRef | null
  created_at: string
  updated_at: string
  counts: StatusCounts
}

export interface ReviewDetail extends ReviewSummary {
  report_md: string | null
  counts_by_kind: Record<ItemKind, StatusCounts>
  parts: ReviewPart[]
  slice_files: ReviewSliceFile[]
  items: ReviewItem[]
}

export interface ReviewList {
  items: ReviewSummary[]
  total: number
}

export interface DecisionInput {
  status: ItemStatus
  reason?: string
}
