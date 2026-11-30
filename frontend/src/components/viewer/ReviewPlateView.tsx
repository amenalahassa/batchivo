/**
 * One sliced plate of a Preflight review: what the printer will lay down, layer
 * by layer (spec 012, US3).
 *
 * The toolpaths come from the plate's G-code, coloured by the kind of extrusion
 * the slicer marked: walls and infill, and what is printed beside the parts
 * (supports, brim, skirt, prime tower, purge line), each of which can be hidden
 * from the legend. The selected item's objects are outlined on the bed and its
 * layer is shown; items anchored on the plate are pinned where they were made.
 * While commenting, a click on the bed picks the object printed under it (a
 * test coupon as well as a piece of the model) and the layer shown.
 *
 * It lives with the viewer so that three.js stays in the viewer's lazy chunk;
 * the slicing tab loads it with `React.lazy`.
 */
import { useEffect, useMemo, useState } from 'react'
import { Html, Line } from '@react-three/drei'

import { layerOnPlate, objectAt, objectsOnPlate, pinOnPlate } from '@/components/preflight-review/reviewLogic'
import { useReviewPlateToolpath } from '@/hooks/usePreflightReviews'
import { labelNames, labelNear } from '@/lib/viewer/plateObjects'
import { auxiliarySummary, featureEntries, type FeatureEntry } from '@/lib/viewer/toolpathFeatures'
import type { PlateObject, ReviewItem, ReviewPlate, ReviewSliceFile } from '@/types/preflightReview'

import { ReviewPin } from './ReviewAssemblyView'
import { ToolpathView } from './ToolpathView'
import { ViewerCanvas } from './ViewerCanvas'

/** The A1 bed the porte-sac was sliced for; the slicer gives no bed size per plate. */
const BED = { x: 256, y: 256 }

/** A pick on the plate: the point on the bed, the layer shown (1-based) and the object under it. */
export interface PlatePick {
  position: [number, number, number]
  layer: number
  objectName: string | null
}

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

function FeatureLegend({
  entries,
  hidden,
  onToggle,
}: {
  entries: FeatureEntry[]
  hidden: ReadonlySet<string>
  onToggle: (name: string) => void
}) {
  const summary = auxiliarySummary(entries)
  return (
    <div className="border-t px-3 py-2 text-xs" role="group" aria-label="Types de trajet">
      <ul className="flex flex-wrap gap-x-3 gap-y-1">
        {entries.map((entry) => (
          <li key={entry.name || '-'}>
            <label className="flex cursor-pointer items-center gap-1">
              <input
                type="checkbox"
                checked={!hidden.has(entry.name)}
                onChange={() => onToggle(entry.name)}
                aria-label={entry.label}
              />
              <span aria-hidden className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: entry.color }} />
              <span className={entry.auxiliary ? 'font-medium' : undefined}>{entry.label}</span>
            </label>
          </li>
        ))}
      </ul>
      {summary && <p className="mt-1 text-muted-foreground">{summary}</p>}
    </div>
  )
}

export interface PlateToolpathProps {
  reviewId: string
  file: ReviewSliceFile
  plate: ReviewPlate
  items: ReviewItem[]
  selectedItem: ReviewItem | null
  onSelectItem: (item: ReviewItem) => void
  /** While commenting: a click on the bed picks the point, the layer shown and the object. */
  onPick?: (pick: PlatePick) => void
  /** The point of the comment being written. */
  draftPoint?: [number, number, number] | null
}

export function PlateToolpath({
  reviewId,
  file,
  plate,
  items,
  selectedItem,
  onSelectItem,
  onPick,
  draftPoint,
}: PlateToolpathProps) {
  const query = useReviewPlateToolpath(reviewId, file.key, plate.plate_index, true)
  const result = query.data
  const toolpath = result?.kind === 'toolpath' ? result.toolpath : null
  const layers = toolpath?.layers.length ?? 0
  const [layer, setLayer] = useState(0)
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set())
  const wantedLayer = layerOnPlate(selectedItem, plate.key)
  const entries = useMemo(() => (toolpath ? featureEntries(toolpath) : []), [toolpath])
  const names = useMemo(() => (toolpath ? labelNames(toolpath, plate.objects) : []), [toolpath, plate.objects])

  useEffect(() => {
    if (layers === 0) return
    setLayer(wantedLayer ? Math.min(layers, wantedLayer) - 1 : layers - 1)
  }, [layers, wantedLayer, plate.key])

  if (query.isLoading) return <p className="p-6 text-sm text-muted-foreground" role="status">Lecture du G-code de la plaque…</p>
  if (query.isError || !result) return <p className="p-6 text-sm text-destructive">Le fichier tranché n’a pas pu être lu.</p>
  if (!toolpath) return <p className="p-6 text-sm text-muted-foreground">Pas de trajectoires dans ce fichier.</p>

  const lit = objectsOnPlate(selectedItem, plate.key)
  const pins: { item: ReviewItem; at: [number, number, number] }[] = []
  for (const item of items) {
    const at = pinOnPlate(item, plate)
    if (at) pins.push({ item, at })
  }
  const z = toolpath.layers[layer]?.z ?? 0
  const round = (v: number) => Math.round(v * 100) / 100

  return (
    <div className="flex h-full flex-col">
      {onPick && (
        <p className="border-b bg-primary/10 px-3 py-1.5 text-xs" role="status">
          Clique sur un objet du plateau pour y épingler ta note (couche {layer + 1}).
        </p>
      )}
      <div className="min-h-0 flex-1">
        <ViewerCanvas bed={BED} target={[BED.x / 2, BED.y / 2, 10]} extent={BED.x}>
          <ToolpathView toolpath={toolpath} layer={layer} hidden={hidden} />
          {plate.objects.map((object, i) => (
            <Footprint key={`${object.name}-${i}`} object={object} lit={lit.has(object.name)} />
          ))}
          {onPick && (
            // An invisible sheet at the layer shown catches the click anywhere on the bed.
            <mesh
              position={[BED.x / 2, BED.y / 2, z]}
              onClick={(event) => {
                // A drag turns the view; only a click picks.
                if (event.delta > 4) return
                event.stopPropagation()
                const x = round(event.point.x)
                const y = round(event.point.y)
                // The object whose toolpaths pass nearest; its footprint when none is labelled.
                const near = names[labelNear(toolpath, layer, x, y)]
                onPick({
                  position: [x, y, round(z)],
                  layer: layer + 1,
                  objectName: near ?? objectAt(plate.objects, x, y)?.name ?? null,
                })
              }}
            >
              <planeGeometry args={[BED.x, BED.y]} />
              <meshBasicMaterial transparent opacity={0} depthWrite={false} />
            </mesh>
          )}
          {pins.map(({ item, at }) => (
            <Html key={item.id} position={at} zIndexRange={item.id === selectedItem?.id ? [40, 30] : [20, 10]}>
              <ReviewPin item={item} selected={item.id === selectedItem?.id} onSelect={onSelectItem} />
            </Html>
          ))}
          {draftPoint && (
            <Html position={draftPoint} zIndexRange={[50, 40]}>
              <span
                aria-hidden
                className="block h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-primary shadow"
              />
            </Html>
          )}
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
      {entries.length > 0 && (
        <FeatureLegend
          entries={entries}
          hidden={hidden}
          onToggle={(name) =>
            setHidden((prev) => {
              const next = new Set(prev)
              if (next.has(name)) next.delete(name)
              else next.add(name)
              return next
            })
          }
        />
      )}
      {result.kind === 'toolpath' && result.reduced && (
        <p className="px-3 pb-2 text-xs text-muted-foreground">Aperçu réduit : fichier volumineux.</p>
      )}
    </div>
  )
}

export default PlateToolpath
