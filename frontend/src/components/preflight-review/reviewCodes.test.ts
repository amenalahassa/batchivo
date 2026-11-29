// @vitest-environment node
/** Preflight codes in the review (spec 014): resolving, grouping, citing. */
import { describe, expect, it } from 'vitest'

import type { ReviewPart } from '@/types/preflightReview'

import {
  CODE_IN_TEXT,
  allCodes,
  groupBySubmodel,
  normalizeCode,
  objectPart,
  partCodeLabel,
  resolveCode,
  textCites,
  vocabularyLevels,
} from './reviewCodes'

const part = (over: Partial<ReviewPart>): ReviewPart =>
  ({
    id: over.key,
    key: 'unit_00',
    label: 'Cadre',
    members: [],
    placement: 'assembly',
    has_file: true,
    code: null,
    name: null,
    submodel_code: null,
    bodies: [],
    ...over,
  }) as ReviewPart

const review = {
  model_code: 'PSV3',
  submodels: [
    { code: 'PSV3-S1', name: 'Châssis' },
    { code: 'PSV3-S2', name: 'Bras' },
  ],
  parts: [
    part({
      key: 'unit_00',
      code: 'PSV3-P01',
      name: 'Cadre',
      submodel_code: 'PSV3-S1',
      bodies: [{ code: 'PSV3-P01.2', name: 'axe gauche' }],
    }),
    part({ key: 'unit_01', label: 'Bras haut', code: 'PSV3-P02', submodel_code: 'PSV3-S2' }),
    part({ key: 'joint_pair', label: 'Paire', code: 'PSV3-T01', placement: 'standalone' }),
    part({ key: 'loose', label: 'Sans code' }),
  ],
}

describe('codes in text', () => {
  it('finds models, pieces, bodies, zones and coupons, not lower-case words', () => {
    const text = 'PSV3-S2 et PSV3-P03.2:col, PSV3-T01 ; psv3-p01 et ABC sans tiret'
    expect([...text.matchAll(CODE_IN_TEXT)].map((m) => m[0])).toEqual(['PSV3-S2', 'PSV3-P03.2:col', 'PSV3-T01'])
  })

  it('cites a code, its bodies and zones, not a longer number', () => {
    expect(textCites('voir PSV3-P01.2:col', 'PSV3-P01')).toBe(true)
    expect(textCites('voir PSV3-P01', 'PSV3-P01')).toBe(true)
    expect(textCites('voir PSV3-P010', 'PSV3-P01')).toBe(false)
    expect(textCites(null, 'PSV3-P01')).toBe(false)
  })
})

describe('resolveCode', () => {
  it('resolves a piece, a coupon and a zone on a piece', () => {
    expect(resolveCode(review, 'PSV3-P02')).toEqual({
      code: 'PSV3-P02',
      title: 'PSV3-P02 · Bras haut',
      partKeys: ['unit_01'],
    })
    expect(resolveCode(review, 'PSV3-T01')?.partKeys).toEqual(['joint_pair'])
    expect(resolveCode(review, 'PSV3-P02:pied')?.title).toBe('PSV3-P02 · Bras haut (zone pied)')
  })

  it('resolves a sub-model to its parts', () => {
    expect(resolveCode(review, 'PSV3-S1')).toMatchObject({ title: 'PSV3-S1 · Châssis', partKeys: ['unit_00'] })
  })

  it('resolves a listed body and an unlisted one to their piece', () => {
    expect(resolveCode(review, 'PSV3-P01.2')?.title).toBe('PSV3-P01.2 · axe gauche — PSV3-P01')
    expect(resolveCode(review, 'PSV3-P01.9')).toMatchObject({ partKeys: ['unit_00'] })
  })

  it('returns null for an unknown code or an empty sub-model', () => {
    expect(resolveCode(review, 'PSV3-P99')).toBeNull()
    expect(resolveCode({ ...review, submodels: [{ code: 'PSV3-S9', name: 'Vide' }] }, 'PSV3-S9')).toBeNull()
  })
})

describe('listing', () => {
  it('labels a part with its code', () => {
    expect(partCodeLabel({ code: 'PSV3-P01', label: 'Cadre' })).toBe('PSV3-P01 · Cadre')
    expect(partCodeLabel({ code: null, label: 'Cadre' })).toBe('Cadre')
  })

  it('lists every code for suggestions', () => {
    expect(allCodes(review).map((c) => c.code)).toEqual([
      'PSV3-S1',
      'PSV3-S2',
      'PSV3-P01',
      'PSV3-P01.2',
      'PSV3-P02',
      'PSV3-T01',
    ])
  })

  it('groups parts by sub-model, the rest under Autres', () => {
    const groups = groupBySubmodel(review, review.parts)
    expect(groups.map((g) => [g.code, g.name, g.parts.map((p) => p.key)])).toEqual([
      ['PSV3-S1', 'Châssis', ['unit_00']],
      ['PSV3-S2', 'Bras', ['unit_01']],
      [null, 'Autres', ['joint_pair', 'loose']],
    ])
  })

  it('keeps one unnamed group when the review has no sub-models', () => {
    expect(groupBySubmodel({ parts: review.parts }, review.parts)).toEqual([
      { code: null, name: '', parts: review.parts },
    ])
  })

  it('finds the part a sliced object prints, by key or code', () => {
    expect(objectPart(review, 'unit_01.stl')?.code).toBe('PSV3-P02')
    expect(objectPart(review, 'PSV3-T01.3mf')?.key).toBe('joint_pair')
    expect(objectPart(review, 'plateau')).toBeNull()
  })
})

describe('writing codes and the vocabulary (spec 015)', () => {
  it('normalizes a typed code: capitals, zone in lower case', () => {
    expect(normalizeCode(' psv3-p03.2:Col ')).toBe('PSV3-P03.2:col')
    expect(normalizeCode('psv3-s2')).toBe('PSV3-S2')
  })

  it('gives each level an example from the model, or none', () => {
    const levels = vocabularyLevels({
      model_code: 'PSV3',
      model_name: null,
      submodels: [],
      pieces: [{ code: 'PSV3-T01', name: null, label: 'Essai', bodies: [] }],
    })
    expect(levels.map((l) => [l.level, l.example?.code ?? null])).toEqual([
      ['Modèle', 'PSV3'],
      ['Sous-modèle', null],
      ['Pièce', null],
      ['Corps', null],
      ['Zone', null],
      ['Éprouvette', 'PSV3-T01'],
    ])
    expect(levels[0].example?.meaning).toBe('ce modèle')
    expect(levels[5].example?.meaning).toBe('Essai')
  })
})
