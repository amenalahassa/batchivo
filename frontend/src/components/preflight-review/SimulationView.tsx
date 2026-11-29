/**
 * The simulation of a review (spec 013, US1): one card per variant × scenario.
 *
 * The open card shows its video with the items on the timeline, the results
 * the simulation recorded (grip peak, largest pivot peaks, payload drift and
 * loss, fold distance change), its timed events and the variant's FEA table.
 * Every figure is shown as recorded: nothing here is recomputed.
 */
import { cn } from '@/lib/utils'
import type { FeaRow, ReviewItem, ReviewVideo, SimResults } from '@/types/preflightReview'

import { ReviewVideoPlayer, type SeekRequest } from './ReviewVideoPlayer'
import { countOn, itemTouchesVideo, topPivots, videoMarkers, videosByVariant } from './reviewLogic'
import { SIM_EVENT_TEXT, formatTime, formatValue, scenarioText } from './reviewText'

export function ResultsSummary({ results }: { results: SimResults }) {
  const pivots = topPivots(results)
  const payloads = Object.entries(results.payloads ?? {})
  const empty =
    results.grip_peak_n == null && pivots.length === 0 && payloads.length === 0 && results.fold_distance_mm == null
  if (empty) return <p className="text-xs text-muted-foreground">Pas de résultats joints à cette vidéo.</p>
  return (
    <dl className="grid grid-cols-[auto,1fr] gap-x-3 gap-y-1 text-xs">
      <dt className="text-muted-foreground">Pic poignée</dt>
      <dd className="font-medium tabular-nums">{formatValue(results.grip_peak_n, 'N')}</dd>
      {pivots.length > 0 && (
        <>
          <dt className="text-muted-foreground">Pics pivots</dt>
          <dd className="tabular-nums">
            {pivots.map((p) => `${p.name} ${formatValue(p.value, 'N')}`).join(' · ')}
          </dd>
        </>
      )}
      {payloads.map(([name, p]) => (
        <div key={name} className="contents">
          <dt className="text-muted-foreground">Charge « {name} »</dt>
          <dd className={cn('tabular-nums', p.lost && 'font-semibold text-destructive')}>
            dérive {formatValue(p.drift_mm, 'mm')} · {p.lost ? 'perdue' : 'tenue'}
          </dd>
        </div>
      ))}
      {results.fold_distance_mm != null && (
        <>
          <dt className="text-muted-foreground">Écart de pliage</dt>
          <dd className="tabular-nums">{formatValue(results.fold_distance_mm, 'mm')}</dd>
        </>
      )}
    </dl>
  )
}

export function FeaTable({ rows }: { rows: FeaRow[] }) {
  if (rows.length === 0) return null
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-xs" aria-label="Marges FEA">
        <thead className="text-left text-muted-foreground">
          <tr>
            <th className="py-1 pr-2 font-normal">Pièce</th>
            <th className="py-1 pr-2 font-normal">Force</th>
            <th className="py-1 pr-2 font-normal">von Mises p99,5</th>
            <th className="py-1 pr-2 font-normal">Admissible</th>
            <th className="py-1 pr-2 font-normal">Marge</th>
            <th className="py-1 font-normal">Dépl. max</th>
          </tr>
        </thead>
        <tbody className="tabular-nums">
          {rows.map((row) => {
            const weak = row.margin != null && row.margin < 1
            return (
              <tr key={row.name} className={cn('border-t', weak && 'text-destructive')}>
                <td className="py-1 pr-2">{row.name}</td>
                <td className="py-1 pr-2">{formatValue(row.force_n, 'N')}</td>
                <td className="py-1 pr-2">{formatValue(row.von_mises_mpa_p995, 'MPa')}</td>
                <td className="py-1 pr-2">{formatValue(row.allowable_mpa, 'MPa')}</td>
                <td className={cn('py-1 pr-2', weak && 'font-semibold')}>
                  {formatValue(row.margin, '', 2).trim()}
                  {weak && ' ⚠'}
                </td>
                <td className="py-1">{formatValue(row.max_disp_mm, 'mm', 2)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

export interface SimulationViewProps {
  reviewId: string
  videos: ReviewVideo[]
  items: ReviewItem[]
  selectedItem: ReviewItem | null
  selectedVideoKey: string | null
  seek: SeekRequest | null
  canWrite: boolean
  busy?: boolean
  onSelectVideo: (key: string) => void
  onSelectItem: (item: ReviewItem, time: number) => void
  onSeek: (videoKey: string, time: number) => void
  onTimeChange: (time: number) => void
  onAddNote: (body: string, videoKey: string, time: number) => Promise<unknown>
}

export function SimulationView({
  reviewId,
  videos,
  items,
  selectedItem,
  selectedVideoKey,
  seek,
  canWrite,
  busy,
  onSelectVideo,
  onSelectItem,
  onSeek,
  onTimeChange,
  onAddNote,
}: SimulationViewProps) {
  if (videos.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        Aucune vidéo de simulation n’a été publiée. L’agent en ajoute une par scénario avec
        <code className="mx-1 rounded bg-muted px-1">upload_preflight_review_video</code>.
      </p>
    )
  }
  const open = videos.find((v) => v.key === selectedVideoKey) ?? null
  const groups = videosByVariant(videos)

  return (
    <div className="space-y-4">
      {open ? (
        <section aria-label={`Scénario ${open.label}`} className="space-y-3 rounded-lg border bg-card p-3">
          <h3 className="text-sm font-semibold">
            {scenarioText(open.scenario, open.label)}
            {(open.variant_label || open.variant) && (
              <span className="font-normal text-muted-foreground"> · {open.variant_label || open.variant}</span>
            )}
          </h3>
          <ReviewVideoPlayer
            key={open.key}
            reviewId={reviewId}
            video={open}
            markers={videoMarkers(items, open.key)}
            selectedItemId={selectedItem?.id ?? null}
            seek={seek}
            canWrite={canWrite}
            busy={busy}
            onSelectItem={onSelectItem}
            onTimeChange={onTimeChange}
            onAddNote={(body, time) => onAddNote(body, open.key, time)}
          />
          <ResultsSummary results={open.results} />
          {open.events.length > 0 && (
            <ul className="flex flex-wrap gap-1 text-xs" aria-label="Événements de la simulation">
              {open.events.map((event, i) => (
                <li key={i}>
                  <button
                    type="button"
                    className="rounded border px-1.5 py-0.5 hover:bg-muted"
                    onClick={() => onSeek(open.key, event.t)}
                  >
                    {formatTime(event.t)} · {SIM_EVENT_TEXT[event.kind] ?? event.kind}
                    {event.label && ` ${event.label}`}
                    {event.value_n != null && ` (${formatValue(event.value_n, 'N')})`}
                  </button>
                </li>
              ))}
            </ul>
          )}
          <FeaTable rows={open.fea} />
        </section>
      ) : (
        <p className="rounded-lg border border-dashed p-6 text-center text-sm text-muted-foreground">
          Choisis un scénario pour voir sa vidéo et ses résultats.
        </p>
      )}

      {groups.map((group) => (
        <section key={group.variant} aria-label={group.label} className="space-y-2">
          <h3 className="text-sm font-semibold">{group.label}</h3>
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            {group.videos.map((video) => {
              const all = countOn(items, (i) => itemTouchesVideo(i, video.key))
              const openItems = countOn(items, (i) => i.status === 'open' && itemTouchesVideo(i, video.key))
              const lost = Object.values(video.results.payloads ?? {}).some((p) => p.lost)
              return (
                <button
                  key={video.id}
                  type="button"
                  aria-pressed={video.key === selectedVideoKey}
                  onClick={() => onSelectVideo(video.key)}
                  className={cn(
                    'space-y-1 rounded-lg border bg-card p-2 text-left text-xs transition-colors',
                    video.key === selectedVideoKey ? 'border-primary ring-1 ring-primary' : 'hover:border-primary/50',
                    selectedItem && itemTouchesVideo(selectedItem, video.key) && video.key !== selectedVideoKey &&
                      'border-amber-500'
                  )}
                >
                  <span className="block font-medium">{scenarioText(video.scenario, video.label)}</span>
                  <span className="block tabular-nums">
                    {formatTime(video.duration_s)} · poignée {formatValue(video.results.grip_peak_n, 'N')}
                  </span>
                  {lost && <span className="block font-semibold text-destructive">Charge perdue</span>}
                  {all > 0 && (
                    <span className="block font-medium text-primary">
                      {all} retour(s), {openItems} ouvert(s)
                    </span>
                  )}
                </button>
              )
            })}
          </div>
        </section>
      ))}
    </div>
  )
}
