/** Builders of Preflight review test data (spec 012). */
import type {
  ReviewAnchor,
  ReviewDetail,
  ReviewEvent,
  ReviewItem,
  ReviewPart,
  ReviewPlate,
  ReviewSketch,
  ReviewSliceFile,
  ReviewVideo,
} from '@/types/preflightReview'

export const anAnchor = (over: Partial<ReviewAnchor> = {}): ReviewAnchor => ({
  id: 'a1',
  part_key: 'unit_00',
  plate_key: null,
  position: null,
  normal: null,
  object_name: null,
  layer: null,
  label: null,
  ...over,
})

export const anEvent = (over: Partial<ReviewEvent> = {}): ReviewEvent => ({
  id: 'e1',
  item_id: 'i1',
  kind: 'comment',
  body: 'Je fixe le plateau.',
  status_from: null,
  status_to: null,
  author: { id: 'u1', name: 'Konrad' },
  source: 'app',
  created_at: '2026-11-28T05:26:48Z',
  ...over,
})

export const anItem = (over: Partial<ReviewItem> = {}): ReviewItem => ({
  id: 'i1',
  kind: 'finding',
  number: 3,
  title: 'Plateau en porte-à-faux',
  body: 'Le plateau ne tient que par un longeron.',
  severity: 'high',
  rule_ids: ['cantilever.max_ratio'],
  measured_value: '4,2 : 1',
  answers: [],
  status: 'open',
  status_at: null,
  status_by: null,
  sort_order: 0,
  anchors: [anAnchor()],
  events: [],
  ...over,
})

export const aPart = (over: Partial<ReviewPart> = {}): ReviewPart => ({
  id: 'p1',
  key: 'unit_00',
  label: 'Cadre',
  kind: 'unit',
  placement: 'assembly',
  members: ['cadre'],
  figures: {},
  sort_order: 0,
  has_file: true,
  original_filename: 'unit_00.stl',
  file_size: 1000,
  ...over,
})

export const aPlate = (over: Partial<ReviewPlate> = {}): ReviewPlate => ({
  id: 'pl1',
  key: '2_cadre_sans#1',
  plate_index: 1,
  print_time_s: 11580,
  weight_g: 97.4,
  support_used: false,
  layer_count: 501,
  max_z_mm: 100.2,
  warnings: [],
  objects: [{ name: 'plateau', bbox: [10, 10, 100, 100] }],
  has_image: false,
  ...over,
})

export const aSliceFile = (over: Partial<ReviewSliceFile> = {}): ReviewSliceFile => ({
  id: 'sf1',
  key: '2_cadre_sans',
  label: '2 · Cadre — sans supports',
  variant: 'sans',
  slicer: 'BambuStudio 2.1',
  sort_order: 0,
  original_filename: 'cadre.gcode.3mf',
  file_size: 5000,
  plates: [aPlate()],
  ...over,
})

export const aVideo = (over: Partial<ReviewVideo> = {}): ReviewVideo => ({
  id: 'v1',
  key: 'as_modelled.porter',
  label: 'Porter',
  variant: 'as_modelled',
  variant_label: 'tel que modélisé',
  scenario: 'porter',
  sort_order: 0,
  original_filename: 'porter.mp4',
  file_size: 1000,
  has_poster: false,
  duration_s: 4,
  fps: 30,
  camera: null,
  results: {
    grip_peak_n: 41.3,
    pivot_peak_n: { pivot_1: 22.4, pivot_2: 18, pivot_3: 5.1, pivot_4: 2 },
    payloads: { sac: { drift_mm: 3.2, lost: false } },
    fold_distance_mm: 0.4,
  },
  events: [{ t: 1.2, kind: 'peak', label: 'poignée', value_n: 41.3 }],
  fea: [
    { name: 'axe', force_n: 22.4, von_mises_mpa_p995: 18.2, allowable_mpa: 30, margin: 1.65, max_disp_mm: 0.12 },
    { name: 'bague', force_n: 30, von_mises_mpa_p995: 33, allowable_mpa: 30, margin: 0.91, max_disp_mm: 0.3 },
  ],
  ...over,
})

export const aReview = (over: Partial<ReviewDetail> = {}): ReviewDetail => ({
  id: 'r1',
  title: 'Porte-sac v3',
  idea_id: 'idea-1',
  model_id: null,
  source_label: 'preflight check',
  summary: 'Trois points à revoir.',
  created_by: { id: 'agent', name: 'Agent preflight' },
  created_at: '2026-11-27T10:00:00Z',
  updated_at: '2026-11-27T10:00:00Z',
  counts: { open: 2, accepted: 0, rejected: 0 },
  report_md: '# Rapport\nTout va bien sauf C3.',
  counts_by_kind: {
    finding: { open: 1, accepted: 0, rejected: 0 },
    suggestion: { open: 1, accepted: 0, rejected: 0 },
    question: { open: 0, accepted: 0, rejected: 0 },
  },
  parts: [aPart(), aPart({ id: 'p2', key: 'joint_pair', label: 'Paire d’articulations', placement: 'standalone' })],
  slice_files: [aSliceFile()],
  items: [
    anItem({
      anchors: [anAnchor(), anAnchor({ id: 'a2', part_key: null, plate_key: '2_cadre_sans#1', object_name: 'plateau' })],
    }),
    anItem({
      id: 'i2',
      kind: 'suggestion',
      number: 7,
      title: 'Ajouter un second longeron',
      severity: null,
      answers: [3],
      sort_order: 1,
      anchors: [anAnchor({ id: 'a3', part_key: 'joint_pair' })],
    }),
  ],
  ...over,
})

export const aSketch = (over: Partial<ReviewSketch> = {}): ReviewSketch => ({
  id: 'sk1',
  idea_id: 'idea1',
  iteration: 2,
  label: 'vue-de-face.png',
  caption: 'Vue de face',
  created_at: '2026-11-28T10:00:00Z',
  image_path: '/api/v1/ideas/idea1/entries/sk1/image?variant=full',
  thumbnail_path: '/api/v1/ideas/idea1/entries/sk1/image?variant=thumb',
  ...over,
})
