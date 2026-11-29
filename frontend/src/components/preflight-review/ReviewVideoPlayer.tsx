/**
 * A simulation video of a review with its items on the timeline (spec 013, US2–US3).
 *
 * The video is fetched with the signed-in client and played from a blob URL,
 * so seeking works without range requests. Our own scrubber replaces the
 * native one so that markers can sit on it: each item anchored at a time is a
 * marker with its number in its severity colour (clicking seeks and selects
 * it), each recorded event (peak, release, lost, fold) a small tick. A member
 * can add a note at the current time.
 */
import { useEffect, useRef, useState } from 'react'
import { Pause, Play, SkipBack, SkipForward } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { useReviewVideo, useReviewVideoPoster } from '@/hooks/usePreflightReviews'
import { cn } from '@/lib/utils'
import type { ReviewItem, ReviewVideo } from '@/types/preflightReview'

import type { VideoMarker } from './reviewLogic'
import { SEVERITY_CLASS, SIM_EVENT_TEXT, formatTime, itemLabel } from './reviewText'

/** A request to seek; `nonce` makes the same time requestable twice. */
export interface SeekRequest {
  videoKey: string
  time: number
  nonce: number
}

export interface ReviewVideoPlayerProps {
  reviewId: string
  video: ReviewVideo
  markers: VideoMarker[]
  selectedItemId: string | null
  seek: SeekRequest | null
  canWrite: boolean
  busy?: boolean
  onSelectItem: (item: ReviewItem, time: number) => void
  onTimeChange: (time: number) => void
  onAddNote: (body: string, time: number) => Promise<unknown>
}

function percent(time: number, duration: number): string {
  return `${Math.min(100, Math.max(0, (time / duration) * 100))}%`
}

export function ReviewVideoPlayer({
  reviewId,
  video,
  markers,
  selectedItemId,
  seek,
  canWrite,
  busy = false,
  onSelectItem,
  onTimeChange,
  onAddNote,
}: ReviewVideoPlayerProps) {
  const { blob, isLoading, isError } = useReviewVideo(reviewId, video.key)
  const ref = useRef<HTMLVideoElement>(null)
  const [url, setUrl] = useState<string | null>(null)
  const [time, setTime] = useState(0)
  const [duration, setDuration] = useState<number>(video.duration_s ?? 0)
  const [playing, setPlaying] = useState(false)
  const [unplayable, setUnplayable] = useState(false)
  const [note, setNote] = useState('')
  const [noteError, setNoteError] = useState<string | null>(null)
  const pendingSeek = useRef<number | null>(null)
  const step = 1 / (video.fps || 30)

  const posterBlob = useReviewVideoPoster(reviewId, video.key, video.has_poster)
  const [posterUrl, setPosterUrl] = useState<string | undefined>(undefined)

  useEffect(() => {
    if (!blob) return
    const objectUrl = URL.createObjectURL(blob)
    setUrl(objectUrl)
    return () => URL.revokeObjectURL(objectUrl)
  }, [blob])

  useEffect(() => {
    if (!posterBlob) return
    const objectUrl = URL.createObjectURL(posterBlob)
    setPosterUrl(objectUrl)
    return () => URL.revokeObjectURL(objectUrl)
  }, [posterBlob])

  const goTo = (target: number) => {
    const element = ref.current
    const clamped = Math.max(0, duration ? Math.min(duration, target) : target)
    setTime(clamped)
    onTimeChange(clamped)
    if (!element || element.readyState < 1) {
      pendingSeek.current = clamped
      return
    }
    element.currentTime = clamped
  }

  useEffect(() => {
    if (seek && seek.videoKey === video.key) {
      ref.current?.pause()
      goTo(seek.time)
    }
    // Only a new request seeks; goTo reads the latest element itself.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seek?.nonce, seek?.videoKey, video.key])

  const toggle = () => {
    const element = ref.current
    if (!element) return
    if (element.paused) void element.play().catch(() => setUnplayable(true))
    else element.pause()
  }

  const submitNote = async () => {
    setNoteError(null)
    try {
      await onAddNote(note.trim(), time)
      setNote('')
    } catch {
      setNoteError('La note n’a pas pu être ajoutée. Réessaie.')
    }
  }

  const span = duration || video.duration_s || 0
  // Markers closer than ~2 % of the timeline are stacked, so none hides another.
  const rows: number[] = []
  const placed: { time: number; row: number }[] = []
  for (const marker of markers) {
    const near = placed.filter((p) => span > 0 && Math.abs(p.time - marker.time) < span * 0.02)
    const row = near.length === 0 ? 0 : Math.max(...near.map((p) => p.row)) + 1
    placed.push({ time: marker.time, row })
    rows.push(row)
  }
  const stack = Math.max(0, ...rows)

  return (
    <div className="space-y-2">
      <div className="relative aspect-video w-full overflow-hidden rounded-lg border bg-black">
        {url && !unplayable && (
          <video
            ref={ref}
            src={url}
            poster={posterUrl}
            className="h-full w-full object-contain"
            muted
            playsInline
            preload="auto"
            aria-label={`Vidéo ${video.label}`}
            onLoadedMetadata={(e) => {
              const element = e.currentTarget
              if (Number.isFinite(element.duration)) setDuration(element.duration)
              if (pendingSeek.current != null) {
                element.currentTime = pendingSeek.current
                pendingSeek.current = null
              }
            }}
            onTimeUpdate={(e) => {
              setTime(e.currentTarget.currentTime)
              onTimeChange(e.currentTarget.currentTime)
            }}
            onPlay={() => setPlaying(true)}
            onPause={() => setPlaying(false)}
            onError={() => setUnplayable(true)}
          />
        )}
        {(isLoading || (!url && !isError)) && (
          <p className="absolute inset-0 flex items-center justify-center text-sm text-white/80" role="status">
            Chargement de la vidéo…
          </p>
        )}
        {(isError || unplayable) && (
          <p className="absolute inset-0 flex flex-col items-center justify-center gap-2 p-4 text-center text-sm text-white/90">
            {isError ? 'La vidéo n’a pas pu être chargée.' : 'Ce navigateur ne lit pas cette vidéo (H.264 attendu).'}
            {!isError && url && (
              <a href={url} download={video.original_filename ?? `${video.key}.mp4`} className="underline">
                Télécharger le fichier
              </a>
            )}
          </p>
        )}
      </div>

      <div className="flex items-center gap-2 text-xs">
        <Button size="sm" variant="outline" onClick={() => goTo(time - step)} aria-label="Image précédente">
          <SkipBack className="h-4 w-4" aria-hidden />
        </Button>
        <Button size="sm" onClick={toggle} aria-label={playing ? 'Pause' : 'Lecture'} disabled={!url}>
          {playing ? <Pause className="h-4 w-4" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}
        </Button>
        <Button size="sm" variant="outline" onClick={() => goTo(time + step)} aria-label="Image suivante">
          <SkipForward className="h-4 w-4" aria-hidden />
        </Button>
        <span className="tabular-nums" aria-live="off">
          {formatTime(time)} / {formatTime(span)}
        </span>
      </div>

      <div className="relative pt-1" style={{ paddingBottom: 28 + stack * 22 }}>
        <input
          type="range"
          aria-label="Position dans la vidéo"
          min={0}
          max={span || 0}
          step={step}
          value={Math.min(time, span || time)}
          onChange={(e) => goTo(Number(e.target.value))}
          className="w-full"
        />
        {span > 0 &&
          video.events.map((event, i) => (
            <button
              key={`ev-${i}`}
              type="button"
              title={`${SIM_EVENT_TEXT[event.kind] ?? event.kind}${event.label ? ` · ${event.label}` : ''} à ${formatTime(event.t)}`}
              aria-label={`Événement ${SIM_EVENT_TEXT[event.kind] ?? event.kind} à ${formatTime(event.t)}`}
              onClick={() => goTo(event.t)}
              className="absolute top-0 h-2 w-1 -translate-x-1/2 rounded-sm bg-slate-400"
              style={{ left: percent(event.t, span) }}
            />
          ))}
        {span > 0 &&
          markers.map(({ item, time: at }, index) => (
            <button
              key={`${item.id}-${at}`}
              type="button"
              aria-label={`Repère ${itemLabel(item.kind, item.number)} à ${formatTime(at)} : ${item.title}`}
              title={`${itemLabel(item.kind, item.number)} · ${item.title}`}
              onClick={() => {
                goTo(at)
                onSelectItem(item, at)
              }}
              className={cn(
                'absolute top-5 flex h-5 min-w-5 -translate-x-1/2 items-center justify-center rounded-full px-1 text-[10px] font-semibold shadow ring-1 ring-white',
                item.severity ? SEVERITY_CLASS[item.severity] : 'bg-violet-600 text-white',
                item.id === selectedItemId ? 'z-10 scale-125' : item.status !== 'open' && 'opacity-50'
              )}
              style={{ left: percent(at, span), marginTop: rows[index] * 22 }}
            >
              {itemLabel(item.kind, item.number)}
            </button>
          ))}
      </div>

      {canWrite && (
        <div className="space-y-1">
          <Textarea
            aria-label="Note à ce moment"
            placeholder={`Une remarque à ${formatTime(time)}…`}
            value={note}
            maxLength={10000}
            onChange={(e) => setNote(e.target.value)}
            className="min-h-12 text-sm"
          />
          <Button size="sm" variant="outline" disabled={busy || !note.trim()} onClick={submitNote}>
            Ajouter une note à {formatTime(time)}
          </Button>
          {noteError && (
            <p role="alert" className="text-xs text-destructive">
              {noteError}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
