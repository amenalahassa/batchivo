/**
 * One finding, suggestion or question of a review (spec 012, US1 and US2).
 *
 * Collapsed, it shows its number, severity, title and status; selected, it
 * shows the rule ids, the measured value, where it sits, its thread (replies
 * and decisions, oldest first) and, for members, the reply box and the
 * accept / reject / reopen actions. Each decision is kept in the history.
 * While a simulation video is open (spec 013), a reply can be pinned at its
 * current time, and a reply made at a time shows a chip that seeks there.
 * Codes (spec 014) in the title, body and replies link to the pieces they name.
 */
import { useState } from 'react'
import { Bot, Check, MapPin, RotateCcw, X } from 'lucide-react'

import { Button } from '@/components/ui/button'

import { CodeText } from './CodeText'
import { CODE_IN_TEXT, type ResolvedCode } from './reviewCodes'
import { Textarea } from '@/components/ui/textarea'
import { cn } from '@/lib/utils'
import type { ItemStatus, ReviewItem, VideoMoment } from '@/types/preflightReview'

import {
  KIND_TEXT,
  SEVERITY_CLASS,
  SEVERITY_TEXT,
  STATUS_CLASS,
  STATUS_TEXT,
  eventHeadline,
  formatTime,
  formatWhen,
  itemLabel,
} from './reviewText'

export interface ItemCardProps {
  item: ReviewItem
  selected: boolean
  canWrite: boolean
  /** Label of each part / plate key, for the "where" line. */
  placeLabel: (anchor: ReviewItem['anchors'][number]) => string
  /** Findings this suggestion answers, as "C3 · title". */
  answers?: ReviewItem[]
  busy?: boolean
  onSelect: (item: ReviewItem) => void
  onReply: (item: ReviewItem, body: string, at?: VideoMoment) => Promise<unknown>
  /** The open video and its current time, to pin a reply there (spec 013). */
  videoMoment?: VideoMoment | null
  /** Resolve a Preflight code (spec 014) and focus it; codes link only when both are given. */
  resolveCode?: (code: string) => ResolvedCode | null
  onCode?: (code: string) => void
  /** Seek a video to a reply's time. */
  onSeek?: (videoKey: string, time: number) => void
  onDecide: (item: ReviewItem, status: ItemStatus, reason?: string) => Promise<unknown>
}

export function StatusBadge({ status }: { status: ItemStatus }) {
  return (
    <span className={cn('rounded border px-1.5 py-0.5 text-[11px] font-medium', STATUS_CLASS[status])}>
      {STATUS_TEXT[status]}
    </span>
  )
}

export function ItemNumber({ item }: { item: ReviewItem }) {
  return (
    <span
      className={cn(
        'inline-flex h-6 min-w-6 items-center justify-center rounded-full px-1.5 text-xs font-semibold',
        item.severity ? SEVERITY_CLASS[item.severity] : 'bg-violet-600 text-white',
        item.status !== 'open' && 'opacity-60'
      )}
    >
      {itemLabel(item.kind, item.number)}
    </span>
  )
}

function Thread({
  item,
  onSeek,
  resolveCode,
  onCode,
}: {
  item: ReviewItem
  onSeek?: ItemCardProps['onSeek']
  resolveCode?: ItemCardProps['resolveCode']
  onCode?: ItemCardProps['onCode']
}) {
  if (item.events.length === 0) {
    return <p className="text-xs text-muted-foreground">Pas encore de réponse.</p>
  }
  return (
    <ol className="space-y-2" aria-label="Fil de discussion">
      {item.events.map((event) => (
        <li key={event.id} className="rounded-md bg-muted/60 p-2 text-xs">
          <p className="flex flex-wrap items-center gap-1 text-muted-foreground">
            <span className="font-medium text-foreground">{eventHeadline(event)}</span>
            {event.source === 'agent' && (
              <span className="inline-flex items-center gap-0.5 rounded bg-violet-100 px-1 text-violet-800 dark:bg-violet-900 dark:text-violet-100">
                <Bot className="h-3 w-3" aria-hidden /> agent
              </span>
            )}
            <span>· {formatWhen(event.created_at)}</span>
            {event.video_key && event.time_s != null && (
              <button
                type="button"
                className="rounded bg-sky-100 px-1 text-sky-900 hover:underline dark:bg-sky-900 dark:text-sky-100"
                onClick={() => onSeek?.(event.video_key as string, event.time_s as number)}
                disabled={!onSeek}
                title="Aller à ce moment de la vidéo"
              >
                ▶ à {formatTime(event.time_s)}
              </button>
            )}
          </p>
          {event.body && (
            <p className="mt-1 whitespace-pre-wrap">
              <CodeText text={event.body} resolve={resolveCode} onCode={onCode} />
            </p>
          )}
        </li>
      ))}
    </ol>
  )
}

export function ItemCard({
  item,
  selected,
  canWrite,
  placeLabel,
  answers = [],
  busy = false,
  videoMoment = null,
  onSeek,
  resolveCode,
  onCode,
  onSelect,
  onReply,
  onDecide,
}: ItemCardProps) {
  const [reply, setReply] = useState('')
  const [pinned, setPinned] = useState(true)
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)

  const run = async (action: () => Promise<unknown>, after?: () => void) => {
    setError(null)
    try {
      await action()
      after?.()
    } catch {
      setError('L’action n’a pas abouti. Réessaie.')
    }
  }

  const places = [...new Set(item.anchors.map(placeLabel))]
  // The title sits in the select button, where links cannot: its codes are linked below.
  const titleCodes = [...new Set([...item.title.matchAll(CODE_IN_TEXT)].map((m) => m[0]))]

  return (
    <article
      aria-label={`${KIND_TEXT[item.kind].one} ${itemLabel(item.kind, item.number)}`}
      aria-current={selected ? 'true' : undefined}
      className={cn(
        'rounded-lg border bg-card p-3 text-sm transition-colors',
        selected ? 'border-primary ring-1 ring-primary' : 'hover:border-primary/50'
      )}
    >
      <button
        type="button"
        className="flex w-full items-start gap-2 text-left"
        onClick={() => onSelect(item)}
        aria-expanded={selected}
      >
        <ItemNumber item={item} />
        <span className="flex-1">
          <span className="font-medium">
            <CodeText text={item.title} resolve={resolveCode} />
          </span>
          <span className="mt-1 flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
            {item.severity && <span>{SEVERITY_TEXT[item.severity]}</span>}
            {places.length > 0 && (
              <span className="inline-flex items-center gap-0.5">
                <MapPin className="h-3 w-3" aria-hidden />
                {places.length === 1 ? places[0] : `${places.length} emplacements`}
              </span>
            )}
            {places.length === 0 && <span>Toute la pièce</span>}
            {item.events.filter((e) => e.kind === 'comment').length > 0 && (
              <span>· {item.events.filter((e) => e.kind === 'comment').length} réponse(s)</span>
            )}
          </span>
        </span>
        <StatusBadge status={item.status} />
      </button>

      {selected && (
        <div className="mt-3 space-y-3 border-t pt-3">
          {titleCodes.length > 0 && onCode && (
            <p className="flex flex-wrap items-center gap-1 text-xs">
              <span className="text-muted-foreground">Cite</span>
              <CodeText text={titleCodes.join(' ')} resolve={resolveCode} onCode={onCode} />
            </p>
          )}
          {item.body && (
            <p className="whitespace-pre-wrap">
              <CodeText text={item.body} resolve={resolveCode} onCode={onCode} />
            </p>
          )}
          {(item.measured_value || item.rule_ids.length > 0) && (
            <dl className="grid grid-cols-[auto,1fr] gap-x-2 gap-y-1 text-xs">
              {item.measured_value && (
                <>
                  <dt className="text-muted-foreground">Mesure</dt>
                  <dd>{item.measured_value}</dd>
                </>
              )}
              {item.rule_ids.length > 0 && (
                <>
                  <dt className="text-muted-foreground">Règle kb</dt>
                  <dd className="flex flex-wrap gap-1">
                    {item.rule_ids.map((rule) => (
                      <code key={rule} className="rounded bg-muted px-1">
                        {rule}
                      </code>
                    ))}
                  </dd>
                </>
              )}
            </dl>
          )}
          {answers.length > 0 && (
            <p className="text-xs">
              <span className="text-muted-foreground">Répond à </span>
              {answers.map((f) => `${itemLabel(f.kind, f.number)} · ${f.title}`).join(' ; ')}
            </p>
          )}
          {places.length > 1 && (
            <ul className="list-inside list-disc text-xs text-muted-foreground">
              {places.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          )}
          {item.status !== 'open' && item.status_at && (
            <p className="text-xs text-muted-foreground">
              {STATUS_TEXT[item.status]} par {item.status_by?.name ?? '—'} le {formatWhen(item.status_at)}
            </p>
          )}

          <Thread item={item} onSeek={onSeek} resolveCode={resolveCode} onCode={onCode} />

          {canWrite && (
            <div className="space-y-2">
              <Textarea
                aria-label="Ta réponse"
                placeholder="Répondre, préciser, poser une question à l’agent…"
                value={reply}
                maxLength={10000}
                onChange={(e) => setReply(e.target.value)}
                className="min-h-16 text-sm"
              />
              {videoMoment && (
                <label className="flex items-center gap-1 text-xs">
                  <input type="checkbox" checked={pinned} onChange={(e) => setPinned(e.target.checked)} />
                  Épingler la réponse à {formatTime(videoMoment.time_s)} de la vidéo
                </label>
              )}
              <div className="flex flex-wrap gap-2">
                <Button
                  size="sm"
                  disabled={busy || !reply.trim()}
                  onClick={() =>
                    run(
                      () => onReply(item, reply.trim(), videoMoment && pinned ? videoMoment : undefined),
                      () => setReply('')
                    )
                  }
                >
                  Répondre
                </Button>
                {item.status !== 'accepted' && (
                  <Button
                    size="sm"
                    variant="outline"
                    className="border-emerald-600 text-emerald-700"
                    disabled={busy}
                    onClick={() => run(() => onDecide(item, 'accepted'))}
                  >
                    <Check className="mr-1 h-4 w-4" aria-hidden /> Valider
                  </Button>
                )}
                {item.status !== 'rejected' && !rejecting && (
                  <Button
                    size="sm"
                    variant="outline"
                    className="border-rose-600 text-rose-700"
                    disabled={busy}
                    onClick={() => setRejecting(true)}
                  >
                    <X className="mr-1 h-4 w-4" aria-hidden /> Rejeter
                  </Button>
                )}
                {item.status !== 'open' && (
                  <Button size="sm" variant="ghost" disabled={busy} onClick={() => run(() => onDecide(item, 'open'))}>
                    <RotateCcw className="mr-1 h-4 w-4" aria-hidden /> Rouvrir
                  </Button>
                )}
              </div>
              {rejecting && (
                <div className="space-y-2 rounded-md border border-rose-300 p-2">
                  <Textarea
                    aria-label="Raison du rejet"
                    placeholder="Pourquoi ? (facultatif)"
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    className="min-h-12 text-sm"
                  />
                  <div className="flex gap-2">
                    <Button
                      size="sm"
                      variant="destructive"
                      disabled={busy}
                      onClick={() =>
                        run(
                          () => onDecide(item, 'rejected', reason.trim() || undefined),
                          () => {
                            setRejecting(false)
                            setReason('')
                          }
                        )
                      }
                    >
                      Confirmer le rejet
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setRejecting(false)}>
                      Annuler
                    </Button>
                  </div>
                </div>
              )}
              {error && (
                <p role="alert" className="text-xs text-destructive">
                  {error}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </article>
  )
}
