/**
 * One sliced plate of a Preflight review: its toolpaths with a layer slider
 * (spec 012, US3).
 *
 * The selected item's objects are outlined on the bed and its layer is shown;
 * items anchored on an object are pinned there. It lives with the viewer so
 * that three.js stays in the viewer's lazy chunk; the slicing tab loads it
 * with `React.lazy`.
 */
import { useEffect, useState } from 'react'
import { Html, Line } from '@react-three/drei'

import { layerOnPlate, objectsOnPlate } from '@/components/preflight-review/reviewLogic'
import { useReviewPlateToolpath } from '@/hooks/usePreflightReviews'
import type { PlateObject, ReviewItem, ReviewPlate, ReviewSliceFile } from '@/types/preflightReview'

import { ReviewPin } from './ReviewAssemblyView'
import { ToolpathView } from './ToolpathView'
import { ViewerCanvas } from './ViewerCanvas'

/** The A1 bed the porte-sac was sliced for; the slicer gives no bed size per plate. */
const BED = { x: 256, y: 256 }

function Footprint({ object, lit }: { object: PlateObject; lit: boolean }) {
  const [x0, y0, x1, y1] = object.bbox
  const z = 0.3
  return (
    <Line
      points={[
        [x0, y0, z],
        [x1, y0, z],
        [x1, y1, z],
        [x0, y1, z],
        [x0, y0, z],
      ]}
      color={lit ? '#dc2626' : '#94a3b8'}
      lineWidth={lit ? 4 : 1}
      transparent
      opacity={lit ? 1 : 0.6}
      // Drawn over the toolpaths, so the footprint stays visible at any layer.
      depthTest={false}
      renderOrder={lit ? 3 : 2}
    />
  )
}

export interface PlateToolpathProps {
  reviewId: string
  file: ReviewSliceFile
  plate: ReviewPlate
  items: ReviewItem[]
  selectedItem: ReviewItem | null
  onSelectItem: (item: ReviewItem) => void
}

export function PlateToolpath({ reviewId, file, plate, items, selectedItem, onSelectItem }: PlateToolpathProps) {
  const query = useReviewPlateToolpath(reviewId, file.key, plate.plate_index, true)
  const result = query.data
  const layers = result?.kind === 'toolpath' ? result.toolpath.layers.length : 0
  const [layer, setLayer] = useState(0)
  const wantedLayer = layerOnPlate(selectedItem, plate.key)

  useEffect(() => {
    if (layers === 0) return
    setLayer(wantedLayer ? Math.min(layers, wantedLayer) - 1 : layers - 1)
  }, [layers, wantedLayer, plate.key])

  if (query.isLoading) return <p className="p-6 text-sm text-muted-foreground" role="status">Lecture du G-code de la plaque…</p>
  if (query.isError || !result) return <p className="p-6 text-sm text-destructive">Le fichier tranché n’a pas pu être lu.</p>
  if (result.kind !== 'toolpath') return <p className="p-6 text-sm text-muted-foreground">Pas de trajectoires dans ce fichier.</p>

  const lit = objectsOnPlate(selectedItem, plate.key)
  const pins: { item: ReviewItem; object: PlateObject }[] = []
  for (const item of items) {
    const names = objectsOnPlate(item, plate.key)
    const first = plate.objects.find((o) => names.has(o.name))
    if (first) pins.push({ item, object: first })
  }
  const z = result.toolpath.layers[layer]?.z ?? 0

  return (
    <div className="flex h-full flex-col">
      <div className="min-h-0 flex-1">
        <ViewerCanvas bed={BED} target={[BED.x / 2, BED.y / 2, 10]} extent={BED.x}>
          <ToolpathView toolpath={result.toolpath} layer={layer} />
          {plate.objects.map((object, i) => (
            <Footprint key={`${object.name}-${i}`} object={object} lit={lit.has(object.name)} />
          ))}
          {pins.map(({ item, object }) => (
            <Html
              key={item.id}
              position={[(object.bbox[0] + object.bbox[2]) / 2, (object.bbox[1] + object.bbox[3]) / 2, 1]}
              zIndexRange={item.id === selectedItem?.id ? [40, 30] : [20, 10]}
            >
              <ReviewPin item={item} selected={item.id === selectedItem?.id} onSelect={onSelectItem} />
            </Html>
          ))}
        </ViewerCanvas>
      </div>
      {layers > 1 && (
        <label className="flex items-center gap-2 border-t px-3 py-2 text-xs">
          <span className="whitespace-nowrap">
            Couche {layer + 1} / {layers} · z = {z.toFixed(2).replace('.', ',')} mm
          </span>
          <input
            type="range"
            aria-label="Couche"
            min={0}
            max={layers - 1}
            value={layer}
            onChange={(e) => setLayer(Number(e.target.value))}
            className="flex-1"
          />
        </label>
      )}
      {result.reduced && (
        <p className="px-3 pb-2 text-xs text-muted-foreground">Aperçu réduit : fichier volumineux.</p>
      )}
    </div>
  )
}

export default PlateToolpath
