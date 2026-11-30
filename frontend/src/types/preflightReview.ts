/**
 * Preflight visual reviews (specs 012 and 013), mirroring `backend/app/schemas/preflight_review.py`.
 */

export type Vector3 = [number, number, number]
export type PartKind = 'unit' | 'part'
export type Placement = 'assembly' | 'standalone'
export type ItemKind = 'finding' | 'suggestion' | 'question' | 'note'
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
  /** Preflight nomenclature (spec 014): PSV3-P03 or PSV3-T01, its name, sub-model, bodies. */
  code?: string | null
  name?: string | null
  submodel_code?: string | null
  bodies?: CodedBody[]
  /** Taken over from the previous review, not published again by this one. */
  carried?: boolean
}

export interface CodedBody {
  code: string
  name: string
  solid_index?: number | null
  centroid_mm?: Vector3 | null
}

export interface Submodel {
  code: string
  name: string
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
  /** Taken over from the previous review, not published again by this one. */
  carried?: boolean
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
  /** A moment of a simulation video (spec 013). */
  video_key?: string | null
  time_s?: number | null
  /** The Preflight code the anchor is about (spec 015), e.g. PSV3-P03.2:col. */
  code?: string | null
  /** A sketch of the review's idea (spec 015); its point is `sketchPoint` [x, y] in 0–1. */
  sketch_entry_id?: string | null
}

/** A sketch of the review's idea, to comment on (spec 015). */
export interface ReviewSketch {
  id: string
  idea_id: string
  iteration: number
  label: string
  caption: string | null
  created_at: string
  image_path: string
  thumbnail_path: string | null
}

/** Where a new note sits (spec 015): any one target, or a code alone, or nothing (global). */
export interface AnchorInput {
  part_key?: string
  plate_key?: string
  video_key?: string
  sketch_entry_id?: string
  time_s?: number
  position?: number[]
  normal?: number[]
  object_name?: string
  layer?: number
  code?: string
}

export interface NoteInput {
  body: string
  severity?: Severity
  anchors: AnchorInput[]
}

/** How a model's parts are named (spec 015), from its most recent coded review. */
export interface ModelVocabulary {
  model_id: string
  review_id: string
  review_title: string
  model_code: string
  model_name: string | null
  submodels: Submodel[]
  pieces: {
    code: string
    name: string | null
    label: string
    part_key: string
    submodel_code: string | null
    bodies: CodedBody[]
  }[]
}

/** One FEA row of `fea.json`, as the simulation wrote it. */
export interface FeaRow {
  name: string
  force_n?: number | null
  von_mises_mpa_p995?: number | null
  allowable_mpa?: number | null
  margin?: number | null
  max_disp_mm?: number | null
}

/** A timed event of a scenario: a peak, a release, a lost payload, a fold. */
export interface SimEvent {
  t: number
  kind: string
  label?: string | null
  pivot?: string | null
  value_n?: number | null
}

export interface SimResults {
  grip_peak_n?: number | null
  pivot_peak_n?: Record<string, number>
  payloads?: Record<string, { drift_mm?: number | null; lost?: boolean | null }>
  fold_distance_mm?: number | null
}

/** A rendered simulation scenario (spec 013). */
export interface ReviewVideo {
  id: string
  key: string
  label: string
  variant: string | null
  variant_label: string | null
  scenario: string | null
  sort_order: number
  original_filename: string | null
  file_size: number
  has_poster: boolean
  duration_s: number | null
  fps: number | null
  camera: Record<string, unknown> | null
  results: SimResults
  events: SimEvent[]
  fea: FeaRow[]
  /** Taken over from the previous review, not published again by this one. */
  carried?: boolean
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
  video_key?: string | null
  time_s?: number | null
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
  model_code?: string | null
  model_name?: string | null
  /** The review this one took over (its parts, sliced files, videos, codes, sim report). */
  previous_review_id?: string | null
}

export interface ReviewDetail extends ReviewSummary {
  report_md: string | null
  /** The title of the review this one took over, while it exists. */
  previous_review_title?: string | null
  sim_report_md?: string | null
  submodels?: Submodel[]
  counts_by_kind: Partial<Record<ItemKind, StatusCounts>>
  parts: ReviewPart[]
  slice_files: ReviewSliceFile[]
  videos?: ReviewVideo[]
  sketches?: ReviewSketch[]
  items: ReviewItem[]
}

export interface ReviewList {
  items: ReviewSummary[]
  total: number
}

/** Where a reply or a note was made in a video. */
export interface VideoMoment {
  video_key: string
  time_s: number
}

export interface DecisionInput {
  status: ItemStatus
  reason?: string
}
