/**
 * What each kind of extrusion is called and how it is drawn in the toolpath
 * viewer. Slicers name features differently (`Outer wall` in Bambu Studio and
 * Orca, `External perimeter` in PrusaSlicer, `WALL-OUTER` in Cura); they are
 * folded into one list so a plate reads the same whatever sliced it.
 */

import type { Toolpath } from './gcode'

export type FeatureKind =
  | 'outer-wall'
  | 'inner-wall'
  | 'overhang-wall'
  | 'sparse-infill'
  | 'solid-infill'
  | 'top-surface'
  | 'bottom-surface'
  | 'bridge'
  | 'gap-infill'
  | 'shell'
  | 'ironing'
  | 'support'
  | 'support-interface'
  | 'brim'
  | 'skirt'
  | 'prime-tower'
  | 'purge'
  | 'other'

interface KindInfo {
  label: string
  color: string
  /** Printed beside the part rather than as part of it: supports, brim, tower, purge. */
  auxiliary?: boolean
}

export const FEATURE_KINDS: Record<FeatureKind, KindInfo> = {
  'outer-wall': { label: 'Paroi extérieure', color: '#f97316' },
  'inner-wall': { label: 'Paroi intérieure', color: '#facc15' },
  'overhang-wall': { label: 'Paroi en surplomb', color: '#2563eb' },
  'sparse-infill': { label: 'Remplissage', color: '#b91c1c' },
  'solid-infill': { label: 'Remplissage plein', color: '#9333ea' },
  'top-surface': { label: 'Surface du dessus', color: '#ef4444' },
  'bottom-surface': { label: 'Surface du dessous', color: '#0d9488' },
  bridge: { label: 'Pont', color: '#60a5fa' },
  'gap-infill': { label: 'Comblement', color: '#e5e7eb' },
  shell: { label: 'Coque verticale', color: '#a3a3a3' },
  ironing: { label: 'Lissage', color: '#f9a8d4' },
  support: { label: 'Support', color: '#22c55e', auxiliary: true },
  'support-interface': { label: 'Interface de support', color: '#15803d', auxiliary: true },
  brim: { label: 'Bordure (brim)', color: '#06b6d4', auxiliary: true },
  skirt: { label: 'Jupe', color: '#0891b2', auxiliary: true },
  'prime-tower': { label: 'Tour de purge', color: '#84cc16', auxiliary: true },
  purge: { label: 'Ligne de purge / code machine', color: '#ec4899', auxiliary: true },
  other: { label: 'Autre extrusion', color: '#64748b' },
}

/** Lower-case slicer names, with spaces and dashes folded, to a kind. */
const NAMES: [RegExp, FeatureKind][] = [
  [/^(outer wall|external perimeter|wall outer|perimeter external)$/, 'outer-wall'],
  [/^(inner wall|perimeter|wall inner|internal perimeter)$/, 'inner-wall'],
  [/^(overhang wall|overhang perimeter)$/, 'overhang-wall'],
  [/^(sparse infill|internal infill|fill|infill)$/, 'sparse-infill'],
  [/^(internal solid infill|solid infill)$/, 'solid-infill'],
  [/^(top surface|top solid infill|skin)$/, 'top-surface'],
  [/^(bottom surface|bottom solid infill)$/, 'bottom-surface'],
  [/^(bridge|internal bridge|bridge infill|overhang)$/, 'bridge'],
  [/^gap (infill|fill)$/, 'gap-infill'],
  [/^floating vertical shell$/, 'shell'],
  [/^ironing$/, 'ironing'],
  [/^(support|support material|support transition|tree support)$/, 'support'],
  [/^(support interface|support material interface)$/, 'support-interface'],
  [/^brim$/, 'brim'],
  [/^(skirt|skirt brim)$/, 'skirt'],
  [/^(prime tower|wipe tower)$/, 'prime-tower'],
  [/^(custom|purge|start gcode)$/, 'purge'],
]

export function featureKind(name: string): FeatureKind {
  const folded = name.toLowerCase().replace(/[-_/]+/g, ' ').replace(/\s+/g, ' ').trim()
  for (const [re, kind] of NAMES) if (re.test(folded)) return kind
  return 'other'
}

export function featureInfo(name: string): KindInfo & { kind: FeatureKind } {
  const kind = featureKind(name)
  return { kind, ...FEATURE_KINDS[kind] }
}

export interface FeatureEntry {
  name: string
  label: string
  color: string
  auxiliary: boolean
  segments: number
}

/** The features a toolpath holds, auxiliary ones (supports, brim…) first, with their size. */
export function featureEntries(toolpath: Pick<Toolpath, 'features' | 'featureNames'>): FeatureEntry[] {
  const counts = new Map<number, number>()
  for (const f of toolpath.features) counts.set(f, (counts.get(f) ?? 0) + 1)
  const entries: FeatureEntry[] = []
  for (const [index, segments] of counts) {
    const name = toolpath.featureNames[index] ?? ''
    const info = featureInfo(name)
    entries.push({ name, label: info.label, color: info.color, auxiliary: Boolean(info.auxiliary), segments })
  }
  return entries.sort((a, b) => Number(b.auxiliary) - Number(a.auxiliary) || b.segments - a.segments)
}

/** What the plate prints beside its parts, in words, so a missing brim or support is plain. */
export function auxiliarySummary(entries: FeatureEntry[]): string {
  const kinds = new Set(entries.map((e) => featureInfo(e.name).kind))
  const missing = [
    !kinds.has('support') && !kinds.has('support-interface') && 'support',
    !kinds.has('brim') && 'bordure',
    !kinds.has('skirt') && 'jupe',
    !kinds.has('prime-tower') && 'tour de purge',
  ].filter(Boolean)
  return missing.length > 0 ? `Pas de ${missing.join(', ')} dans ce G-code.` : ''
}
