/**
 * Preflight's names and codes in the review (spec 014): PSV3 (model), PSV3-S2
 * (sub-model), PSV3-P03 (piece), PSV3-T01 (test coupon), PSV3-P03.2 (CAD body),
 * PSV3-P03.2:col (named zone). See `.claude/skills/preflight/kb/nomenclature.md`.
 *
 * A code is resolved to the review's parts it names: a piece or a coupon to its
 * part, a body or a zone to the part that holds the body, a sub-model to all its
 * parts. No per-body mesh exists yet, so a body highlights its piece.
 */
import type { ReviewDetail, ReviewPart } from '@/types/preflightReview'

/** A code in free text (item titles, bodies, replies). */
export const CODE_IN_TEXT = /\b[A-Z0-9]{2,6}-(?:S\d+|[PT]\d{2,3})(?:\.\d+)?(?::[a-z0-9-]+)?/g

export interface ResolvedCode {
  code: string
  /** What the code names, e.g. "axe (milieu gauche) — PSV3-P01". */
  title: string
  partKeys: string[]
}

type CodedReview = Pick<ReviewDetail, 'parts'> & Partial<Pick<ReviewDetail, 'submodels' | 'model_code'>>

/** "PSV3-P03 · Bras du haut" when the part has a code; its label otherwise. */
export function partCodeLabel(part: Pick<ReviewPart, 'code' | 'label'>): string {
  return part.code ? `${part.code} · ${part.label}` : part.label
}

export function resolveCode(review: CodedReview, raw: string): ResolvedCode | null {
  const code = raw.trim()
  const [element, zone] = code.split(':')
  const zoneText = zone ? ` (zone ${zone})` : ''
  const submodel = review.submodels?.find((s) => s.code === element)
  if (submodel) {
    const keys = review.parts.filter((p) => p.submodel_code === submodel.code).map((p) => p.key)
    return keys.length > 0 ? { code, title: `${submodel.code} · ${submodel.name}`, partKeys: keys } : null
  }
  const piece = review.parts.find((p) => p.code === element)
  if (piece) {
    return { code, title: `${partCodeLabel(piece)}${zoneText}`, partKeys: [piece.key] }
  }
  for (const part of review.parts) {
    const body = part.bodies?.find((b) => b.code === element)
    if (body) {
      return { code, title: `${body.code} · ${body.name}${zoneText} — ${part.code}`, partKeys: [part.key] }
    }
  }
  // A body the review does not list still belongs to its piece (PSV3-P03.7 → PSV3-P03).
  const pieceCode = element.split('.')[0]
  const holder = pieceCode !== element ? review.parts.find((p) => p.code === pieceCode) : undefined
  if (holder) return { code, title: `${element}${zoneText} — ${partCodeLabel(holder)}`, partKeys: [holder.key] }
  return null
}

/** Every code of the review, for suggestions: sub-models, pieces, bodies. */
export function allCodes(review: CodedReview): { code: string; name: string }[] {
  const codes: { code: string; name: string }[] = []
  for (const s of review.submodels ?? []) codes.push({ code: s.code, name: s.name })
  for (const part of review.parts) {
    if (part.code) codes.push({ code: part.code, name: part.name || part.label })
    for (const body of part.bodies ?? []) codes.push({ code: body.code, name: body.name })
  }
  return codes
}

export interface SubmodelGroup {
  code: string | null
  name: string
  parts: ReviewPart[]
}

/** Parts grouped by sub-model, in the review's sub-model order; the rest last, under "Autres". */
export function groupBySubmodel(review: CodedReview, parts: ReviewPart[]): SubmodelGroup[] {
  const groups: SubmodelGroup[] = (review.submodels ?? []).map((s) => ({
    code: s.code,
    name: s.name,
    parts: parts.filter((p) => p.submodel_code === s.code),
  }))
  const known = new Set(groups.map((g) => g.code))
  const rest = parts.filter((p) => !p.submodel_code || !known.has(p.submodel_code))
  if (rest.length > 0) groups.push({ code: null, name: groups.length > 0 ? 'Autres' : '', parts: rest })
  return groups.filter((g) => g.parts.length > 0)
}

/** The part a sliced object prints: its name without extension is a part key or a code. */
export function objectPart(review: CodedReview, objectName: string): ReviewPart | null {
  const stem = objectName.replace(/\.(stl|3mf|step|obj)$/i, '')
  return review.parts.find((p) => p.key === stem || (p.code && p.code === stem)) ?? null
}

/** True when the text cites the code (or a body or zone under it). */
export function textCites(text: string | null | undefined, code: string): boolean {
  if (!text) return false
  for (const match of text.matchAll(CODE_IN_TEXT)) {
    const cited = match[0]
    if (cited === code || cited.startsWith(`${code}.`) || cited.startsWith(`${code}:`)) return true
  }
  return false
}
