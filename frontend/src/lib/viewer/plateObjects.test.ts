/**
 * @vitest-environment node
 *
 * Which object of a sliced plate is under a click: object labels in the G-code
 * matched to the plate's listed objects, then the nearest toolpath.
 */
import { describe, expect, it } from 'vitest'

import { objectMarker, parseGcode } from './gcode'
import { labelBoxes, labelNames, labelNear } from './plateObjects'

// A Bambu plate: a long bar laid diagonally (its footprint covers the coupon)
// and a small coupon beside it, two layers, a purge line first.
const gcode = [
  '; FEATURE: Custom',
  'G90',
  'M83',
  'G1 X5 Y5 Z0.2 F3000',
  'G1 X5 Y100 E5',
  '; CHANGE_LAYER',
  '; OBJECT_ID: 258',
  '; start printing object, unique label id: 258',
  '; FEATURE: Outer wall',
  'G1 Z0.2',
  'G1 X20 Y20',
  'G1 X200 Y200 E9',
  '; stop printing object, unique label id: 258',
  '; start printing object, unique label id: 269',
  'G1 X150 Y40',
  'G1 X170 Y40 E1',
  'G1 X170 Y60 E1',
  '; stop printing object, unique label id: 269',
  '; CHANGE_LAYER',
  '; start printing object, unique label id: 258',
  'G1 Z0.4',
  'G1 X20 Y20',
  'G1 X200 Y200 E9',
  '; stop printing object, unique label id: 258',
].join('\n')

const listed = [
  { name: 'barre.stl', bbox: [19, 19, 201, 201] as [number, number, number, number] },
  { name: 'coupon.stl', bbox: [149, 39, 171, 61] as [number, number, number, number] },
]

describe('object labels in the G-code', () => {
  it('reads Bambu, PrusaSlicer and Cura markers', () => {
    expect(objectMarker(' start printing object, unique label id: 258')).toBe('258')
    expect(objectMarker(' stop printing object, unique label id: 258')).toBe('')
    expect(objectMarker(' printing object cube.stl id:0 copy 0')).toBe('cube.stl id:0 copy 0')
    expect(objectMarker(' stop printing object cube.stl id:0 copy 0')).toBe('')
    expect(objectMarker('MESH:coupon.stl')).toBe('coupon.stl')
    expect(objectMarker('MESH:NONMESH')).toBe('')
    expect(objectMarker(' OBJECT_ID: 258')).toBeNull()
  })

  it('tags each segment with the object it prints, the purge line with none', () => {
    const path = parseGcode(gcode)
    expect(Array.from(path.objects, (o) => path.objectIds[o])).toEqual(['', '258', '269', '269', '258'])
  })

  it('keeps the labels in a reduced preview', () => {
    const path = parseGcode(gcode)
    const all = Array.from(path.objects)
    expect(Array.from(parseGcode(gcode, { maxSegments: 100 }).objects)).toEqual(all)
  })
})

describe('matching labels to the listed objects', () => {
  it('measures each label’s toolpaths', () => {
    const path = parseGcode(gcode)
    const boxes = labelBoxes(path)
    expect(boxes[0]).toBeNull()
    expect(boxes[path.objectIds.indexOf('269')]).toEqual([150, 40, 170, 60])
  })

  it('names each label by the footprint it overlaps best, each footprint once', () => {
    const path = parseGcode(gcode)
    const names = labelNames(path, listed)
    expect(names[path.objectIds.indexOf('258')]).toBe('barre.stl')
    expect(names[path.objectIds.indexOf('269')]).toBe('coupon.stl')
    expect(names[0]).toBeNull()
    // Nothing overlapping enough: no name rather than a wrong one.
    expect(labelNames(path, [{ name: 'ailleurs.stl', bbox: [210, 210, 250, 250] }]).every((n) => n === null)).toBe(true)
  })

  it('takes a label that is already a listed name as it is', () => {
    const path = parseGcode('M83\n; CHANGE_LAYER\nG1 Z0.2\n;MESH:coupon.stl\nG1 X1 Y1\nG1 X2 Y1 E1\n')
    expect(labelNames(path, listed)[1]).toBe('coupon.stl')
  })
})

describe('the label under a click', () => {
  const path = parseGcode(gcode)
  const coupon = path.objectIds.indexOf('269')
  const bar = path.objectIds.indexOf('258')

  it('is the nearest toolpath, not the largest footprint holding the point', () => {
    // (160, 41) lies in the bar's footprint too, but only the coupon prints there.
    expect(labelNear(path, 0, 160, 41)).toBe(coupon)
    expect(labelNear(path, 0, 100, 101)).toBe(bar)
  })

  it('looks at the layers below when the layer shown prints nothing near', () => {
    expect(labelNear(path, 1, 160, 41)).toBe(coupon)
    expect(labelNear(path, 1, 100, 100)).toBe(bar)
  })

  it('is none far from every object, on the purge line, or on a missing layer', () => {
    expect(labelNear(path, 0, 240, 10)).toBe(0)
    expect(labelNear(path, 0, 5, 50)).toBe(0)
    expect(labelNear(path, 9, 160, 41)).toBe(0)
  })
})
