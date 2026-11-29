/**
 * One Preflight review (specs 012, 013): the model in 3D, the sliced plates,
 * the simulation videos and the report, with every finding, suggestion and question anchored where it
 * applies, answered, accepted or rejected in place.
 *
 * One selection drives both views: choosing an item highlights its parts,
 * opens a plate it sits on, opens its video at its moment, and expands its
 * thread. A Preflight code (spec 014), clicked in a text or typed in the code
 * field, shows the pieces it names and narrows the list to them.
 */
import { Suspense, lazy, useMemo, useState } from 'react'
import { Link } from '@tanstack/react-router'

import { useIdeaRoles } from '@/components/ideas/useIdeaRoles'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useAddNote, useDecideItem, usePreflightReview, useReplyToItem } from '@/hooks/usePreflightReviews'
import { apiErrorStatus } from '@/lib/apiError'
import { cn } from '@/lib/utils'
import type { ReviewDetail, ReviewItem, VideoMoment } from '@/types/preflightReview'

import { ItemsPanel, type StatusFilter } from './ItemsPanel'
import {
  countOn,
  findPlate,
  itemTouchesPart,
  itemTouchesPlate,
  itemTouchesVideo,
  partKeysOf,
  placeLabelFor,
  plateKeysOf,
  timeOnVideo,
  videoKeysOf,
  videoTitle,
} from './reviewLogic'
import type { SeekRequest } from './ReviewVideoPlayer'
import { SimulationView } from './SimulationView'
import { STATUS_TEXT, formatWhen } from './reviewText'
import {
  type ResolvedCode,
  allCodes,
  groupBySubmodel,
  partCodeLabel,
  resolveCode as resolveReviewCode,
  textCites,
} from './reviewCodes'
import { PlateList, SliceView } from './SliceView'

// three.js stays in the viewer's lazy chunk (spec 004, FR-024).
const AssemblyView = lazy(() => import('@/components/viewer/ReviewAssemblyView'))

type Tab = 'model' | 'slice' | 'simulation' | 'report'

function Totals({ review }: { review: ReviewDetail }) {
  const plates = review.slice_files.flatMap((f) => f.plates)
  return (
    <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
      {(['open', 'accepted', 'rejected'] as const).map((s) => (
        <div key={s} className="flex gap-1">
          <dt className="text-muted-foreground">{STATUS_TEXT[s]}s</dt>
          <dd className="font-semibold">{review.counts[s]}</dd>
        </div>
      ))}
      <div className="flex gap-1">
        <dt className="text-muted-foreground">Pièces</dt>
        <dd className="font-semibold">{review.parts.length}</dd>
      </div>
      <div className="flex gap-1">
        <dt className="text-muted-foreground">Plaques</dt>
        <dd className="font-semibold">{plates.length}</dd>
      </div>
      <div className="flex gap-1">
        <dt className="text-muted-foreground">Vidéos</dt>
        <dd className="font-semibold">{review.videos?.length ?? 0}</dd>
      </div>
    </dl>
  )
}

export function ReviewPage({ reviewId }: { reviewId: string }) {
  const { canWrite } = useIdeaRoles()
  const { review, isLoading, error } = usePreflightReview(reviewId)
  const reply = useReplyToItem(reviewId)
  const decide = useDecideItem(reviewId)
  const addNote = useAddNote(reviewId)

  const [tab, setTab] = useState<Tab>('model')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [partKey, setPartKey] = useState<string | null>(null)
  const [plateKey, setPlateKey] = useState<string | null>(null)
  const [standalone, setStandalone] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [videoKey, setVideoKey] = useState<string | null>(null)
  const [seek, setSeek] = useState<SeekRequest | null>(null)
  const [videoTime, setVideoTime] = useState(0)
  const [codeFocus, setCodeFocus] = useState<ResolvedCode | null>(null)
  const [codeQuery, setCodeQuery] = useState('')

  const placeLabel = useMemo(() => (review ? placeLabelFor(review) : () => ''), [review])

  if (isLoading) return <p className="text-sm text-muted-foreground">Chargement de la revue…</p>
  if (error || !review) {
    return (
      <div className="space-y-2">
        <h1 className="text-xl font-semibold">
          {apiErrorStatus(error) === 404 || !error ? 'Revue introuvable' : 'La revue n’a pas pu être chargée'}
        </h1>
        <Link to="/preflight-reviews" className="text-primary underline">
          Toutes les revues
        </Link>
      </div>
    )
  }

  const items = review.items
  const selected = items.find((i) => i.id === selectedId) ?? null
  const assemblyParts = review.parts.filter((p) => p.placement === 'assembly')
  const standaloneParts = review.parts.filter((p) => p.placement === 'standalone')
  const shownParts = standalone ? review.parts.filter((p) => p.key === standalone) : assemblyParts
  const partsByKey = new Map(review.parts.map((p) => [p.key, p]))

  const selectItem = (item: ReviewItem | null) => {
    setSelectedId(item?.id ?? null)
    if (!item) return
    const keys = partKeysOf(item)
    if (keys.length > 0) {
      const inAssembly = keys.some((k) => partsByKey.get(k)?.placement === 'assembly')
      const alone = keys.find((k) => partsByKey.get(k)?.placement === 'standalone')
      if (standalone && !keys.includes(standalone)) setStandalone(inAssembly ? null : (alone ?? null))
      else if (!standalone && !inAssembly && alone) setStandalone(alone)
      if (partKey && !keys.includes(partKey)) setPartKey(null)
    }
    const plates = plateKeysOf(item)
    if (plates.length > 0 && (!plateKey || !plates.includes(plateKey))) setPlateKey(plates[0])
    const videoKeys = videoKeysOf(item)
    if (videoKeys.length > 0) {
      const key = videoKey && videoKeys.includes(videoKey) ? videoKey : videoKeys[0]
      openVideoAt(key, timeOnVideo(item, key))
    }
  }

  const openVideoAt = (key: string, time: number | null) => {
    setVideoKey(key)
    if (time != null) setSeek({ videoKey: key, time, nonce: Date.now() })
  }

  const resolveCode = (code: string) => resolveReviewCode(review, code)
  const focusCode = (code: string) => {
    const resolved = resolveCode(code)
    if (!resolved) return false
    setCodeFocus(resolved)
    setPartKey(null)
    setSelectedId(null)
    const inAssembly = resolved.partKeys.some((k) => partsByKey.get(k)?.placement === 'assembly')
    setStandalone(inAssembly ? null : resolved.partKeys[0])
    setTab('model')
    return true
  }

  const selectPart = (key: string) => {
    setCodeFocus(null)
    const next = key === partKey ? null : key
    setPartKey(next)
    if (next && selected && !itemTouchesPart(selected, next)) setSelectedId(null)
  }

  const onReply = (item: ReviewItem, body: string, at?: VideoMoment) =>
    reply.mutateAsync({ itemId: item.id, body, at })
  const onDecide = (item: ReviewItem, status: ReviewItem['status'], reason?: string) =>
    decide.mutateAsync({ itemId: item.id, status, reason })
  const busy = reply.isPending || decide.isPending || addNote.isPending
  const onSeek = (key: string, time: number) => {
    openVideoAt(key, time)
    setTab('simulation')
  }
  const onAddNote = async (body: string, key: string, time: number) => {
    const note = await addNote.mutateAsync({ body, at: { video_key: key, time_s: time } })
    setSelectedId(note.id)
    return note
  }
  const cardProps = {
    onSeek,
    resolveCode,
    onCode: focusCode,
    canWrite,
    placeLabel,
    onReply,
    onDecide,
    busy,
    allItems: items,
    selectedId,
    onSelect: selectItem,
    status: statusFilter,
    onStatusChange: setStatusFilter,
  }

  const citesFocus = (i: ReviewItem) =>
    codeFocus !== null &&
    (codeFocus.partKeys.some((k) => itemTouchesPart(i, k)) ||
      [i.title, i.body, ...i.events.map((e) => e.body)].some((t) => textCites(t, codeFocus.code)))
  const partItems = codeFocus
    ? items.filter(citesFocus)
    : partKey
      ? items.filter((i) => itemTouchesPart(i, partKey))
      : items
  const codes = allCodes(review)
  const plateItems = plateKey ? items.filter((i) => itemTouchesPlate(i, plateKey)) : items
  const plateRef = findPlate(review, plateKey)
  const highlightedPlates = new Set(plateKeysOf(selected))
  const videos = review.videos ?? []
  const openVideo = videos.find((v) => v.key === videoKey) ?? null
  const videoItems = openVideo ? items.filter((i) => itemTouchesVideo(i, openVideo.key)) : items

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
        <Link to="/preflight-reviews" className="hover:underline">
          ← Revues preflight
        </Link>
        {review.idea_id && (
          <Link to="/ideas/$ideaId" params={{ ideaId: review.idea_id }} className="hover:underline">
            · Idée liée
          </Link>
        )}
      </div>
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold">{review.title}</h1>
        {review.source_label && <p className="text-sm text-muted-foreground">{review.source_label}</p>}
        {review.summary && <p className="text-sm">{review.summary}</p>}
        <Totals review={review} />
        {codes.length > 0 && (
          <form
            className="flex flex-wrap items-center gap-2 text-sm"
            onSubmit={(e) => {
              e.preventDefault()
              if (focusCode(codeQuery.trim().toUpperCase().replace(/:(.*)$/, (m) => m.toLowerCase())))
                setCodeQuery('')
            }}
          >
            {review.model_code && (
              <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-xs" title={review.model_name ?? ''}>
                {review.model_code}
              </span>
            )}
            <input
              aria-label="Aller au code"
              list="review-codes"
              placeholder="Code, ex. PSV3-P03"
              value={codeQuery}
              onChange={(e) => setCodeQuery(e.target.value)}
              className="h-8 w-48 rounded border bg-background px-2 font-mono text-xs"
            />
            <datalist id="review-codes">
              {codes.map((c) => (
                <option key={c.code} value={c.code}>
                  {c.name}
                </option>
              ))}
            </datalist>
            <Button size="sm" variant="outline" type="submit" disabled={!codeQuery.trim()}>
              Afficher
            </Button>
          </form>
        )}
        <p className="text-xs text-muted-foreground">
          Publiée le {formatWhen(review.created_at)}
          {review.created_by && ` par ${review.created_by.name}`}
        </p>
      </header>

      <Tabs value={tab} onValueChange={(v) => setTab(v as Tab)}>
        <TabsList>
          <TabsTrigger value="model">Modèle 3D</TabsTrigger>
          <TabsTrigger value="slice">Tranchage</TabsTrigger>
          <TabsTrigger value="simulation">Simulation</TabsTrigger>
          <TabsTrigger value="report">Rapport</TabsTrigger>
        </TabsList>

        <TabsContent value="model">
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_420px]">
            <div className="space-y-3 lg:sticky lg:top-2">
              <div className="flex flex-wrap gap-1 text-xs" role="toolbar" aria-label="Pièces">
                <Button
                  size="sm"
                  variant={standalone ? 'outline' : 'default'}
                  onClick={() => setStandalone(null)}
                >
                  Assemblage
                </Button>
                {standaloneParts.map((p) => (
                  <Button
                    key={p.key}
                    size="sm"
                    variant={standalone === p.key ? 'default' : 'outline'}
                    onClick={() => setStandalone(p.key)}
                  >
                    {partCodeLabel(p)}
                  </Button>
                ))}
              </div>
              <div className="h-[60vh] min-h-[360px] overflow-hidden rounded-lg border bg-muted/30">
                <Suspense
                  fallback={<p className="p-6 text-sm text-muted-foreground" role="status">Chargement du visualiseur…</p>}
                >
                  <AssemblyView
                    reviewId={review.id}
                    parts={shownParts}
                    items={items}
                    selectedItem={selected}
                    selectedPartKey={partKey}
                    highlightKeys={codeFocus?.partKeys}
                    onSelectPart={selectPart}
                    onSelectItem={selectItem}
                  />
                </Suspense>
              </div>
              <div className="space-y-2" aria-label="Unités d’impression" role="group">
                {groupBySubmodel(review, shownParts).map((group) => (
                  <div key={group.code ?? 'rest'} className="space-y-1">
                    {group.name && (
                      <p className="text-xs font-medium text-muted-foreground">
                        {group.code ? (
                          <button
                            type="button"
                            className="font-mono hover:underline"
                            onClick={() => focusCode(group.code as string)}
                          >
                            {group.code}
                          </button>
                        ) : null}
                        {group.code ? ' · ' : ''}
                        {group.name}
                      </p>
                    )}
                    <ul className="flex flex-wrap gap-1" aria-label={group.name || 'Unités d’impression'}>
                      {group.parts.map((p) => {
                        const open = countOn(items, (i) => i.status === 'open' && itemTouchesPart(i, p.key))
                        const lit =
                          (selected && itemTouchesPart(selected, p.key)) || codeFocus?.partKeys.includes(p.key)
                        return (
                          <li key={p.key}>
                            <button
                              type="button"
                              aria-pressed={partKey === p.key}
                              onClick={() => selectPart(p.key)}
                              title={[p.name, p.members.join(', ')].filter(Boolean).join(' — ')}
                              className={cn(
                                'rounded-full border px-2 py-0.5 text-xs',
                                partKey === p.key
                                  ? 'border-primary bg-primary text-primary-foreground'
                                  : 'hover:bg-muted',
                                lit && partKey !== p.key && 'border-amber-500'
                              )}
                            >
                              {p.code && <span className="mr-1 font-mono font-semibold">{p.code}</span>}
                              {p.label}
                              {open > 0 && <span className="ml-1 font-semibold">· {open}</span>}
                            </button>
                          </li>
                        )
                      })}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
            <div className="space-y-4">
              <ItemsPanel
                {...cardProps}
                items={partItems}
                kinds={['finding']}
                scopeLabel={
                  codeFocus
                    ? codeFocus.title
                    : partKey
                      ? partCodeLabel(partsByKey.get(partKey) ?? { code: null, label: partKey })
                      : null
                }
                onClearScope={() => {
                  setPartKey(null)
                  setCodeFocus(null)
                }}
              />
              <div className="rounded-lg border p-3">
                <h2 className="mb-2 text-base font-semibold">Corrections suggérées</h2>
                <ItemsPanel {...cardProps} items={partItems} kinds={['suggestion']} hideFilters />
              </div>
              <ItemsPanel {...cardProps} items={partItems} kinds={['question']} hideFilters />
            </div>
          </div>
        </TabsContent>

        <TabsContent value="slice">
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_420px]">
            <div className="min-w-0 space-y-3">
              {/*
                Not sticky: the plate list follows the viewer in this column, so a
                pinned viewer had the list scroll up underneath it (bugcap #62).
              */}
              <div
                role="region"
                aria-label="Visualiseur de tranchage"
                className="h-[60vh] min-h-[360px] overflow-hidden rounded-lg border bg-muted"
              >
                <SliceView
                  review={review}
                  items={items}
                  selectedItem={selected}
                  selectedPlateKey={plateKey}
                  onSelectPlate={setPlateKey}
                  onSelectItem={selectItem}
                />
              </div>
              <PlateList
                review={review}
                items={items}
                selectedPlateKey={plateKey}
                highlightedPlates={highlightedPlates}
                onSelectPlate={(key) => setPlateKey(key === plateKey ? null : key)}
              />
            </div>
            <div>
              <ItemsPanel
                {...cardProps}
                items={plateItems}
                scopeLabel={plateRef ? `${plateRef.file.label}, plaque ${plateRef.plate.plate_index}` : null}
                onClearScope={() => setPlateKey(null)}
              />
            </div>
          </div>
        </TabsContent>

        <TabsContent value="simulation">
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_420px]">
            <div className="lg:sticky lg:top-2">
              <SimulationView
                reviewId={review.id}
                videos={videos}
                items={items}
                selectedItem={selected}
                selectedVideoKey={videoKey}
                seek={seek}
                canWrite={canWrite}
                busy={busy}
                onSelectVideo={(key) => {
                  setVideoKey(key)
                  setVideoTime(0)
                }}
                onSelectItem={(item) => setSelectedId(item.id)}
                onSeek={(key, time) => openVideoAt(key, time)}
                onTimeChange={setVideoTime}
                onAddNote={onAddNote}
              />
            </div>
            <div>
              <ItemsPanel
                {...cardProps}
                items={videoItems}
                videoMoment={openVideo ? { video_key: openVideo.key, time_s: videoTime } : null}
                scopeLabel={openVideo ? videoTitle(openVideo) : null}
                onClearScope={() => setVideoKey(null)}
              />
            </div>
          </div>
        </TabsContent>

        <TabsContent value="report" className="space-y-4">
          {review.report_md ? (
            <pre className="whitespace-pre-wrap rounded-lg border bg-card p-4 text-sm">{review.report_md}</pre>
          ) : (
            <p className="text-sm text-muted-foreground">Pas de rapport joint.</p>
          )}
          {review.sim_report_md && (
            <section aria-label="Rapport de simulation" className="space-y-2">
              <h2 className="text-base font-semibold">Rapport de simulation</h2>
              <pre className="whitespace-pre-wrap rounded-lg border bg-card p-4 text-sm">{review.sim_report_md}</pre>
            </section>
          )}
        </TabsContent>
      </Tabs>
    </div>
  )
}
