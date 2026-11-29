/**
 * How many top-bar entries fit inline (bugcap #62).
 *
 * The desktop nav shows the entries that fit in the width it has and moves the
 * rest into a "More" menu, so the header never pushes the page wider than the
 * window. This is the arithmetic, kept apart from the DOM so it can be tested.
 */

/**
 * The number of leading entries to show inline.
 *
 * @param widths   rendered width of each entry, in order
 * @param available width the nav has
 * @param moreWidth width of the "More" button, needed only when something overflows
 * @param gap      space between two neighbouring buttons
 */
export function fitCount(widths: number[], available: number, moreWidth: number, gap: number): number {
  const total = widths.reduce((sum, w, i) => sum + w + (i > 0 ? gap : 0), 0)
  if (total <= available) return widths.length
  let used = moreWidth
  let count = 0
  for (const w of widths) {
    const next = used + gap + w
    if (next > available) break
    used = next
    count += 1
  }
  return count
}
