/**
 * @vitest-environment node
 *
 * Kinds of extrusion in the toolpath viewer: one list for every slicer's names,
 * the legend's order and what a plate does not print beside its parts.
 */
import { describe, expect, it } from 'vitest'

import { parseGcode } from './gcode'
import { auxiliarySummary, featureEntries, featureInfo, featureKind } from './toolpathFeatures'

describe('featureKind', () => {
  it.each([
    ['Outer wall', 'outer-wall'],
    ['External perimeter', 'outer-wall'],
    ['WALL-OUTER', 'outer-wall'],
    ['Inner wall', 'inner-wall'],
    ['Sparse infill', 'sparse-infill'],
    ['FILL', 'sparse-infill'],
    ['Support', 'support'],
    ['Support material', 'support'],
    ['SUPPORT-INTERFACE', 'support-interface'],
    ['Support interface', 'support-interface'],
    ['Brim', 'brim'],
    ['Skirt', 'skirt'],
    ['Skirt/Brim', 'skirt'],
    ['Prime tower', 'prime-tower'],
    ['Wipe tower', 'prime-tower'],
    ['Custom', 'purge'],
    ['Floating vertical shell', 'shell'],
    ['Something new', 'other'],
    ['', 'other'],
  ])('%s is %s', (name, kind) => {
    expect(featureKind(name)).toBe(kind)
  })

  it('marks what is printed beside the parts as auxiliary', () => {
    expect(featureInfo('Support').auxiliary).toBe(true)
    expect(featureInfo('Brim').label).toBe('Bordure (brim)')
    expect(featureInfo('Prime tower').label).toBe('Tour de purge')
    expect(featureInfo('Outer wall').auxiliary).toBeFalsy()
  })
})

describe('the legend', () => {
  const gcode = [
    '; FEATURE: Custom',
    'G90',
    'M82',
    'G92 E0',
    'G1 X10 Y20 Z0.28 F5000',
    'G1 X10 Y200 E15',
    'M83',
    '; CHANGE_LAYER',
    '; FEATURE: Brim',
    'G1 Z0.2',
    'G1 X50 Y50 E1',
    '; FEATURE: Outer wall',
    'G1 X60 Y50 E1',
    'G1 X60 Y60 E1',
    'G1 X50 Y60 E1',
    '; FEATURE: Support',
    'G1 X55 Y55 E1',
  ].join('\n')

  it('lists every feature, what is printed beside the parts first', () => {
    const entries = featureEntries(parseGcode(gcode))
    expect(entries.map((e) => [e.label, e.segments])).toEqual([
      ['Ligne de purge / code machine', 1],
      ['Bordure (brim)', 1],
      ['Support', 1],
      ['Paroi extérieure', 3],
    ])
  })

  it('says what the plate does not print beside its parts', () => {
    expect(auxiliarySummary(featureEntries(parseGcode(gcode)))).toBe('Pas de jupe, tour de purge dans ce G-code.')
    const bare = featureEntries(parseGcode('M83\n; CHANGE_LAYER\n; FEATURE: Outer wall\nG1 Z0.2\nG1 X1 Y0 E1\n'))
    expect(auxiliarySummary(bare)).toBe('Pas de support, bordure, jupe, tour de purge dans ce G-code.')
  })
})
