/**
 * The slicing result of a review (spec 012, US3).
 *
 * Plates are grouped by sliced file, each with the slicer's image, print time,
 * filament weight, supports and warnings, all as the slicer recorded them.
 * The open plate shows its toolpaths (`viewer/ReviewPlateView`, loaded lazily
 * so three.js stays in the viewer's chunk).
 */
import { Suspense, lazy, useEffect, useState } from 'react'

import { usePlateImage } from '@/hooks/usePreflightReviews'
import { cn } from '@/lib/utils'
import type { ReviewDetail, ReviewItem, ReviewPlate } from '@/types/preflightReview'
import type { PlatePick } from '@/components/viewer/ReviewPlateView'

import { objectPart } from './reviewCodes'
import { countOn, itemTouchesPlate } from './reviewLogic'
import { formatDuration, formatGrams, warningText } from './reviewText'

const PlateToolpath = lazy(() => import('@/components/viewer/ReviewPlateView'))

function PlateImage({ reviewId, plate, alt }: { reviewId: string; plate: ReviewPlate; alt: string }) {
  const { blob, isError } = usePlateImage(reviewId, plate.id, plate.has_image)
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    if (!blob) return
    const objectUrl = URL.createObjectURL(blob)
    setUrl(objectUrl)
    return () => URL.revokeObjectURL(objectUrl)
  }, [blob])
  if (!plate.has_image || isError) {
    return <div className="flex h-24 w-24 items-center justify-center rounded bg-muted text-xs">Pas d’image</div>
  }
  return url ? (
    <img src={url} alt={alt} className="h-24 w-24 rounded bg-muted object-contain" />
  ) : (
    <div className="h-24 w-24 animate-pulse rounded bg-muted" />
  )
}

interface SliceViewProps {
  review: ReviewDetail
  items: ReviewItem[]
  selectedItem: ReviewItem | null
  selectedPlateKey: string | null
  onSelectPlate: (key: string) => void
  onSelectItem: (item: ReviewItem) => void
  /** While commenting on the plate: a click on its bed picks a point, a layer and an object. */
  onPick?: (pick: PlatePick) => void
  draftPoint?: [number, number, number] | null
}

export function PlateList({
  review,
  items,
  selectedPlateKey,
  highlightedPlates,
  onSelectPlate,
}: {
  review: ReviewDetail
  items: ReviewItem[]
  selectedPlateKey: string | null
  highlightedPlates: Set<string>
  onSelectPlate: (key: string) => void
}) {
  if (review.slice_files.length === 0) {
    return <p className="text-sm text-muted-foreground">Aucun résultat de tranchage n’a été publié.</p>
  }
  return (
    <div className="space-y-4">
      {review.slice_files.map((file) => (
        <section key={file.id} aria-label={file.label} className="space-y-2">
          <h3 className="text-sm font-semibold">
            {file.label}
            {file.slicer && <span className="font-normal text-muted-foreground"> · {file.slicer}</span>}
          </h3>
          <div className="grid gap-2 sm:grid-cols-2">
            {file.plates.map((plate) => {
              const open = countOn(items, (i) => i.status === 'open' && itemTouchesPlate(i, plate.key))
              const all = countOn(items, (i) => itemTouchesPlate(i, plate.key))
              return (
                <button
                  key={plate.id}
                  type="button"
                  aria-pressed={plate.key === selectedPlateKey}
                  onClick={() => onSelectPlate(plate.key)}
                  className={cn(
                    'flex gap-3 rounded-lg border bg-card p-2 text-left text-xs transition-colors',
                    plate.key === selectedPlateKey ? 'border-primary ring-1 ring-primary' : 'hover:border-primary/50',
                    highlightedPlates.has(plate.key) && plate.key !== selectedPlateKey && 'border-amber-500'
                  )}
                >
                  <PlateImage reviewId={review.id} plate={plate} alt={`Plaque ${plate.plate_index} de ${file.label}`} />
                  <span className="flex-1 space-y-0.5">
                    <span className="block font-medium">Plaque {plate.plate_index}</span>
                    <span className="block">
                      {formatDuration(plate.print_time_s)} · {formatGrams(plate.weight_g)}
                    </span>
                    <span className="block">
                      {plate.support_used == null ? 'Supports : ?' : plate.support_used ? 'Avec supports' : 'Sans supports'}
                      {plate.layer_count != null && ` · ${plate.layer_count} couches`}
                    </span>
                    <span className="block text-muted-foreground">
                      {plate.objects.length} objet(s)
                      {(() => {
                        const coded = [
                          ...new Set(
                            plate.objects.map((o) => objectPart(review, o.name)?.code).filter(Boolean)
                          ),
                        ]
                        return coded.length > 0 ? (
                          <span className="font-mono text-foreground"> · {coded.join(', ')}</span>
                        ) : null
                      })()}
                    </span>
                    {[...new Set(plate.warnings.map((w) => w.msg))].map((msg) => (
                      <span key={msg} className="block text-amber-700 dark:text-amber-400">
                        ⚠ {warningText(msg)}
                      </span>
                    ))}
                    {all > 0 && (
                      <span className="block font-medium text-primary">
                        {all} retour(s), {open} ouvert(s)
                      </span>
                    )}
                  </span>
                </button>
              )
            })}
          </div>
        </section>
      ))}
    </div>
  )
}

export function SliceView({
  review,
  items,
  selectedItem,
  selectedPlateKey,
  onSelectItem,
  onPick,
  draftPoint,
}: SliceViewProps) {
  const ref = review.slice_files
    .flatMap((file) => file.plates.map((plate) => ({ file, plate })))
    .find((p) => p.plate.key === selectedPlateKey)
  if (!ref) {
    return (
      <p className="flex h-full items-center justify-center p-6 text-sm text-muted-foreground">
        Choisis une plaque pour voir ses trajectoires couche par couche.
      </p>
    )
  }
  return (
    <Suspense fallback={<p className="p-6 text-sm text-muted-foreground" role="status">Chargement du visualiseur…</p>}>
      <PlateToolpath
        key={ref.plate.key}
        reviewId={review.id}
        file={ref.file}
        plate={ref.plate}
        items={items}
        selectedItem={selectedItem}
        onSelectItem={onSelectItem}
        onPick={onPick}
        draftPoint={draftPoint}
      />
    </Suspense>
  )
}
