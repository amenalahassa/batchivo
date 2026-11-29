/**
 * The sketches of the review's idea, to comment on (spec 015).
 *
 * The open sketch shows the pins of the items placed on it; in comment mode a
 * click on the image places a new comment there ([x, y] in 0–1 of the image),
 * and a comment can also be about the whole sketch, with a piece code.
 */
import { type MouseEvent, useState } from 'react'

import { AuthImage } from '@/components/ideas/AuthImage'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import type { AnchorInput, ReviewDetail, ReviewItem, ReviewSketch, Severity } from '@/types/preflightReview'

import { NoteComposer } from './NoteComposer'
import { allCodes } from './reviewCodes'
import { sketchPins } from './reviewLogic'
import { SEVERITY_CLASS, itemLabel } from './reviewText'

export interface SketchViewProps {
  review: ReviewDetail
  items: ReviewItem[]
  selectedItem: ReviewItem | null
  selectedSketchId: string | null
  canWrite: boolean
  busy?: boolean
  onSelectSketch: (id: string) => void
  onSelectItem: (item: ReviewItem) => void
  onAddNote: (body: string, anchors: AnchorInput[]) => Promise<unknown>
}

function pointOf(event: MouseEvent<HTMLElement>): [number, number] {
  const box = event.currentTarget.getBoundingClientRect()
  const clamp = (v: number) => Math.min(1, Math.max(0, Math.round(v * 1000) / 1000))
  return [clamp((event.clientX - box.left) / box.width), clamp((event.clientY - box.top) / box.height)]
}

export function SketchView({
  review,
  items,
  selectedItem,
  selectedSketchId,
  canWrite,
  busy,
  onSelectSketch,
  onSelectItem,
  onAddNote,
}: SketchViewProps) {
  const sketches = review.sketches ?? []
  const [commenting, setCommenting] = useState(false)
  const [point, setPoint] = useState<[number, number] | null>(null)
  const [code, setCode] = useState('')

  if (!review.idea_id) {
    return <p className="text-sm text-muted-foreground">Cette revue n’est liée à aucune idée : pas de croquis.</p>
  }
  if (sketches.length === 0) {
    return <p className="text-sm text-muted-foreground">L’idée liée n’a pas encore de croquis.</p>
  }
  const open: ReviewSketch = sketches.find((s) => s.id === selectedSketchId) ?? sketches[0]
  const pins = sketchPins(items, open.id)
  const stop = () => {
    setCommenting(false)
    setPoint(null)
    setCode('')
  }

  return (
    <div className="space-y-3">
      <ul className="flex flex-wrap gap-2" aria-label="Croquis">
        {sketches.map((s) => (
          <li key={s.id}>
            <button
              type="button"
              aria-pressed={s.id === open.id}
              onClick={() => {
                onSelectSketch(s.id)
                setPoint(null)
              }}
              className={cn(
                'block rounded border p-1 text-left text-xs',
                s.id === open.id ? 'border-primary ring-1 ring-primary' : 'hover:border-primary/50'
              )}
            >
              <AuthImage path={s.thumbnail_path ?? s.image_path} alt={s.label} className="h-16 w-20 rounded" />
              <span className="block max-w-20 truncate">{s.label}</span>
              <span className="block text-muted-foreground">Itération {s.iteration}</span>
            </button>
          </li>
        ))}
      </ul>

      {canWrite && !commenting && (
        <Button size="sm" variant="outline" onClick={() => setCommenting(true)}>
          Commenter ce croquis
        </Button>
      )}
      {commenting && (
        <p className="text-xs text-muted-foreground" role="status">
          Clique sur le croquis pour placer ton commentaire, ou écris-le pour tout le croquis.
        </p>
      )}

      <figure className="space-y-1">
        <div
          role={commenting ? 'button' : undefined}
          aria-label={commenting ? `Placer le commentaire sur ${open.label}` : undefined}
          tabIndex={commenting ? 0 : undefined}
          data-testid="sketch-surface"
          onClick={(e) => {
            if (commenting) setPoint(pointOf(e))
          }}
          className={cn('relative inline-block max-w-full', commenting && 'cursor-crosshair')}
        >
          <AuthImage path={open.image_path} alt={`Croquis ${open.label}`} className="max-h-[60vh] w-auto max-w-full" />
          {pins.map(({ item, x, y }) => (
            <button
              key={`${item.id}-${x}-${y}`}
              type="button"
              aria-label={`Épingle ${itemLabel(item.kind, item.number)} : ${item.title}`}
              title={item.title}
              onClick={(e) => {
                e.stopPropagation()
                onSelectItem(item)
              }}
              style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
              className={cn(
                'absolute flex h-6 min-w-6 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full px-1 text-[11px] font-semibold shadow ring-2 ring-white',
                item.severity ? SEVERITY_CLASS[item.severity as Severity] : 'bg-violet-600 text-white',
                item.id === selectedItem?.id && 'h-8 min-w-8 text-sm',
                item.status !== 'open' && item.id !== selectedItem?.id && 'opacity-50'
              )}
            >
              {itemLabel(item.kind, item.number)}
            </button>
          ))}
          {point && (
            <span
              aria-hidden
              style={{ left: `${point[0] * 100}%`, top: `${point[1] * 100}%` }}
              className="absolute h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-primary shadow"
            />
          )}
        </div>
        {open.caption && <figcaption className="text-xs text-muted-foreground">{open.caption}</figcaption>}
      </figure>

      {commenting && (
        <NoteComposer
          target={
            point
              ? `${open.label}, au point (${Math.round(point[0] * 100)} %, ${Math.round(point[1] * 100)} %)`
              : `tout le croquis ${open.label}`
          }
          codes={allCodes(review)}
          code={code}
          onCodeChange={setCode}
          busy={busy}
          onCancel={stop}
          onSubmit={async (body, normalized) => {
            await onAddNote(body, [
              { sketch_entry_id: open.id, ...(point ? { position: point } : {}), ...(normalized ? { code: normalized } : {}) },
            ])
            stop()
          }}
        />
      )}
    </div>
  )
}
