/**
 * @vitest-environment node
 *
 * Simulation helpers of the review screens (spec 013).
 */
import { describe, expect, it } from 'vitest'

import {
  itemTouchesVideo,
  placeLabelFor,
  timeOnVideo,
  topPivots,
  videoKeysOf,
  videoMarkers,
  videoTitle,
  videosByVariant,
} from './reviewLogic'
import { aReview, aVideo, anAnchor, anItem } from './reviewTestData'
import { formatTime, formatValue, itemLabel, scenarioText } from './reviewText'

const onVideo = (time: number | null, key = 'as_modelled.porter') =>
  anAnchor({ id: `v-${time}`, part_key: null, video_key: key, time_s: time })

describe('simulation logic', () => {
  it('finds the videos and moments of an item', () => {
    const item = anItem({
      anchors: [anAnchor(), onVideo(2.5), onVideo(0.5, 'fixed.plier')],
    })
    expect(itemTouchesVideo(item, 'fixed.plier')).toBe(true)
    expect(itemTouchesVideo(item, 'other')).toBe(false)
    expect(videoKeysOf(item)).toEqual(['as_modelled.porter', 'fixed.plier'])
    expect(timeOnVideo(item, 'as_modelled.porter')).toBe(2.5)
    expect(timeOnVideo(item, 'other')).toBeNull()
    expect(videoKeysOf(null)).toEqual([])
  })

  it('lists timed markers in time order, skipping untimed anchors', () => {
    const a = anItem({ id: 'a', anchors: [onVideo(3)] })
    const b = anItem({ id: 'b', anchors: [onVideo(1), onVideo(null)] })
    expect(videoMarkers([a, b], 'as_modelled.porter').map((m) => [m.item.id, m.time])).toEqual([
      ['b', 1],
      ['a', 3],
    ])
  })

  it('groups videos by variant in scenario order', () => {
    const groups = videosByVariant([
      aVideo({ id: '1', key: 'a.plier', scenario: 'plier', sort_order: 0 }),
      aVideo({ id: '2', key: 'a.porter', scenario: 'porter', sort_order: 1 }),
      aVideo({
        id: '3',
        key: 'f.porter',
        variant: 'fixed',
        variant_label: 'corrigé',
        sort_order: 2,
      }),
      aVideo({ id: '4', key: 'a.custom', scenario: 'autre', sort_order: 3 }),
    ])
    expect(groups.map((g) => g.label)).toEqual(['tel que modélisé', 'corrigé'])
    expect(groups[0].videos.map((v) => v.key)).toEqual(['a.porter', 'a.plier', 'a.custom'])
  })

  it('keeps the three largest pivot peaks', () => {
    expect(topPivots(aVideo().results).map((p) => p.name)).toEqual(['pivot_1', 'pivot_2', 'pivot_3'])
    expect(topPivots({})).toEqual([])
  })

  it('names videos and video anchors', () => {
    const review = aReview({ videos: [aVideo()] })
    expect(videoTitle(aVideo())).toBe('Porter · tel que modélisé')
    expect(placeLabelFor(review)(onVideo(3.14))).toBe('Porter · tel que modélisé à 0:03,1')
    expect(placeLabelFor(review)(onVideo(null, 'gone'))).toBe('gone')
  })

  it('formats times, values, scenarios and note labels', () => {
    expect(formatTime(3.14)).toBe('0:03,1')
    expect(formatTime(75.06)).toBe('1:15,1')
    expect(formatTime(null)).toBe('—')
    expect(formatValue(41.3, 'N')).toBe('41,3 N')
    expect(formatValue(undefined, 'N')).toBe('—')
    expect(scenarioText('lacher', 'x')).toBe('Lâcher')
    expect(scenarioText('autre', 'Autre')).toBe('Autre')
    expect(itemLabel('note', 2)).toBe('N2')
  })
})
