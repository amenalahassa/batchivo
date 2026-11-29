/**
 * @vitest-environment node
 *
 * Top-bar fit arithmetic (bugcap #62).
 */
import { describe, expect, it } from 'vitest'

import { fitCount } from './navOverflow'

describe('fitCount', () => {
  it('shows every entry when they all fit, with no room kept for "More"', () => {
    expect(fitCount([100, 100, 100], 308, 80, 4)).toBe(3)
  })

  it('keeps room for the "More" button when something overflows', () => {
    // 80 (More) + 4 + 100 + 4 + 100 = 288 <= 300; a third entry would need 392.
    expect(fitCount([100, 100, 100], 300, 80, 4)).toBe(2)
  })

  it('shows none inline when only "More" fits', () => {
    expect(fitCount([100, 100], 120, 80, 4)).toBe(0)
  })

  it('treats an unmeasured nav (no layout) as fitting', () => {
    expect(fitCount([0, 0, 0], 0, 0, 0)).toBe(3)
  })

  it('handles no entries', () => {
    expect(fitCount([], 0, 80, 4)).toBe(0)
  })
})
