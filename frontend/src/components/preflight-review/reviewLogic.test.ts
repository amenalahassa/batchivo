/**
 * @vitest-environment node
 *
 * Pure helpers of the Preflight review screens (spec 012).
 */
import { describe, expect, it } from 'vitest'

import {
  answeredFindings,
  carriedCounts,
  carriedText,
  findPlate,
  itemTouchesPart,
  itemTouchesPlate,
  itemsOfKind,
  layerOnPlate,
  objectAt,
  objectsOnPlate,
  pinOnPlate,
  partKeysOf,
  placeLabelFor,
  itemTouchesSketch,
  sketchPins,
  plateKeysOf,
  pointAnchors,
  unionBounds,
  worstSeverityOnPart,
} from './reviewLogic'
import { anAnchor, anEvent, anItem, aReview, aSketch } from './reviewTestData'
import { eventHeadline, formatDuration, formatGrams, itemLabel, warningText } from './reviewText'

describe('reviewLogic', () => {
  const review = aReview()
  const [finding, suggestion] = review.items

  it('sorts items of one kind by order then number', () => {
    const items = [anItem({ id: 'b', number: 2, sort_order: 1 }), anItem({ id: 'a', number: 1, sort_order: 1 }), suggestion]
    expect(itemsOfKind(items, 'finding').map((i) => i.id)).toEqual(['a', 'b'])
  })

  it('tells which parts and plates an item sits on', () => {
    expect(itemTouchesPart(finding, 'unit_00')).toBe(true)
    expect(itemTouchesPart(finding, 'joint_pair')).toBe(false)
    expect(itemTouchesPlate(finding, '2_cadre_sans#1')).toBe(true)
    expect(partKeysOf(finding)).toEqual(['unit_00'])
    expect(plateKeysOf(finding)).toEqual(['2_cadre_sans#1'])
    expect(partKeysOf(null)).toEqual([])
  })

  it('colours a part by its worst open severity, ignoring decided items', () => {
    const items = [
      anItem({ id: 'x', severity: 'low' }),
      anItem({ id: 'y', severity: 'blocking', status: 'accepted' }),
      anItem({ id: 'z', severity: 'medium' }),
    ]
    expect(worstSeverityOnPart(items, 'unit_00')).toBe('medium')
    expect(worstSeverityOnPart(items, 'joint_pair')).toBeNull()
  })

  it('pins only point anchors on the shown parts', () => {
    const pinned = anItem({ anchors: [anAnchor({ position: [1, 2, 3] }), anAnchor({ id: 'b' })] })
    expect(pointAnchors([pinned], new Set(['unit_00']))).toHaveLength(1)
    expect(pointAnchors([pinned], new Set(['joint_pair']))).toHaveLength(0)
  })

  it('finds plates, objects and layers', () => {
    expect(findPlate(review, '2_cadre_sans#1')?.plate.plate_index).toBe(1)
    expect(findPlate(review, 'nope')).toBeNull()
    expect(findPlate(review, null)).toBeNull()
    expect([...objectsOnPlate(finding, '2_cadre_sans#1')]).toEqual(['plateau'])
    const layered = anItem({ anchors: [anAnchor({ part_key: null, plate_key: 'p#1', layer: 56 })] })
    expect(layerOnPlate(layered, 'p#1')).toBe(56)
    expect(layerOnPlate(layered, 'p#2')).toBeNull()
  })

  it('unions bounding boxes', () => {
    expect(unionBounds([])).toBeNull()
    expect(
      unionBounds([
        { min: [0, 0, 0], max: [1, 1, 1] },
        { min: [-1, 2, 0], max: [0, 3, 5] },
      ])
    ).toEqual({ min: [-1, 0, 0], max: [1, 3, 5] })
  })

  it('names the findings a suggestion answers', () => {
    expect(answeredFindings(review.items, suggestion).map((i) => i.number)).toEqual([3])
  })

  it('labels a place by part, or by plate with object and layer', () => {
    const label = placeLabelFor(review)
    expect(label(anAnchor())).toBe('Cadre')
    expect(label(anAnchor({ part_key: 'ghost' }))).toBe('ghost')
    expect(label(anAnchor({ part_key: null, plate_key: '2_cadre_sans#1', object_name: 'plateau', layer: 4 }))).toBe(
      '2 · Cadre — sans supports, plaque 1 (plateau, couche 4)'
    )
  })

  it('labels comments on a sketch, on a code alone and on a body of a part (spec 015)', () => {
    const coded = {
      ...review,
      model_code: 'PSV3',
      submodels: [{ code: 'PSV3-S1', name: 'Châssis' }],
      parts: review.parts.map((p) => (p.key === 'unit_00' ? { ...p, code: 'PSV3-P01', submodel_code: 'PSV3-S1' } : p)),
      sketches: [aSketch()],
    }
    const label = placeLabelFor(coded)
    const sketch = anAnchor({ part_key: null, sketch_entry_id: 'sk1', code: 'PSV3-P01' })
    expect(label(sketch)).toBe('Croquis « vue-de-face.png » · PSV3-P01')
    expect(label(anAnchor({ part_key: null, sketch_entry_id: 'gone' }))).toBe('Croquis')
    expect(label(anAnchor({ part_key: null, code: 'PSV3-S1' }))).toBe('PSV3-S1 · Châssis')
    expect(label(anAnchor({ code: 'PSV3-P01.2:col' }))).toBe('PSV3-P01.2 (zone col) — PSV3-P01 · Cadre')
    expect(label(anAnchor({ code: 'PSV3-P01' }))).toBe('PSV3-P01 · Cadre')
    expect(
      label(anAnchor({ part_key: null, plate_key: '2_cadre_sans#1', object_name: 'plateau', code: 'PSV3-P01' }))
    ).toBe('2 · Cadre — sans supports, plaque 1 (plateau, PSV3-P01)')
  })

  it('finds the pins of a sketch (spec 015)', () => {
    const note = anItem({
      anchors: [
        anAnchor({ part_key: null, sketch_entry_id: 'sk1', position: [0.2, 0.4] as never }),
        anAnchor({ part_key: null, sketch_entry_id: 'sk1', position: null }),
        anAnchor({ part_key: null, sketch_entry_id: 'sk2', position: [0.1, 0.1] as never }),
      ],
    })
    expect(itemTouchesSketch(note, 'sk2')).toBe(true)
    expect(sketchPins([note], 'sk1')).toEqual([{ item: note, x: 0.2, y: 0.4 }])
  })
})

describe('carried over from the previous review', () => {
  it('counts what is shown unchanged and says it in French', () => {
    const review = aReview()
    expect(carriedText(carriedCounts(review))).toBeNull()
    expect(carriedText({ parts: 3, sliceFiles: 29, videos: 4 })).toBe(
      'Repris sans changement : 3 pièces, 29 fichiers tranchés et 4 vidéos',
    )
    expect(carriedText({ parts: 0, sliceFiles: 1, videos: 0 })).toBe('Repris sans changement : 1 fichier tranché')
    expect(
      carriedCounts(aReview({ parts: review.parts.map((p) => ({ ...p, carried: true })), videos: undefined })),
    ).toEqual({ parts: review.parts.length, sliceFiles: 0, videos: 0 })
  })
})

describe('reviewText', () => {
  it('formats labels, durations, weights and history', () => {
    expect(itemLabel('suggestion', 7)).toBe('S7')
    expect(formatDuration(11580)).toBe('3 h 13 min')
    expect(formatDuration(600)).toBe('10 min')
    expect(formatDuration(null)).toBe('—')
    expect(formatGrams(97.4)).toBe('97,4 g')
    expect(formatGrams(undefined)).toBe('—')
    expect(eventHeadline(anEvent({ kind: 'decision', status_to: 'rejected' }))).toBe('Konrad a rejeté')
    expect(eventHeadline(anEvent({ author: null }))).toBe('Quelqu’un')
    expect(warningText('not_support_traditional_timelapse')).toMatch(/Timelapse/)
    expect(warningText('other')).toBe('other')
  })
})

describe('picking on a plate', () => {
  const plate = {
    key: 'eprouvettes#1',
    objects: [
      { name: 'plate_01.stl', bbox: [19.5, 75.8, 236.5, 180.2] as [number, number, number, number] },
      { name: 'coupon.stl', bbox: [30, 80, 60, 100] as [number, number, number, number] },
    ],
  }

  it('finds the smallest footprint under the point, or none off every object', () => {
    expect(objectAt(plate.objects, 40, 90)?.name).toBe('coupon.stl')
    expect(objectAt(plate.objects, 200, 150)?.name).toBe('plate_01.stl')
    expect(objectAt(plate.objects, 5, 5)).toBeNull()
    expect(objectAt([], 1, 1)).toBeNull()
  })

  it('pins an item at its clicked point, else on its object, else nowhere', () => {
    const at = (anchors: Partial<ReturnType<typeof anAnchor>>[]) =>
      pinOnPlate(anItem({ anchors: anchors.map((a) => anAnchor({ part_key: null, ...a })) }), plate)
    expect(at([{ plate_key: plate.key, object_name: 'plate_01.stl', position: [40, 41, 0.6] }])).toEqual([40, 41, 0.6])
    expect(at([{ plate_key: plate.key, object_name: 'coupon.stl' }])).toEqual([45, 90, 1])
    expect(at([{ plate_key: 'other#1', position: [1, 2, 3] }])).toBeNull()
    expect(at([{ plate_key: plate.key, object_name: 'gone.stl' }])).toBeNull()
    expect(at([{ plate_key: plate.key, layer: 4 }])).toBeNull()
  })
})
