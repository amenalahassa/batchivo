/**
 * One Preflight review (specs 012, 013): the model in 3D, the sliced plates,
 * the simulation videos and the report, with every finding, suggestion and question anchored where it
 * applies, answered, accepted or rejected in place.
 *
 * One selection drives both views: choosing an item highlights its parts,
 * opens a plate it sits on, opens its video at its moment, and expands its
 * thread. A Preflight code (spec 014), clicked in a text or typed in the code
 * field, shows the pieces it names and narrows the list to them. The operator
 * comments on a piece (a point in 3D, or a code), a plate, a sketch or the
 * whole review, and reads the model's vocabulary (spec 015).
 */
import { Suspense, lazy, useMemo, useState } from 'react'
import { Link } from '@tanstack/react-router'

import { useIdeaRoles } from '@/components/ideas/useIdeaRoles'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useAddNote, useDecideItem, usePreflightReview, useReplyToItem } from '@/hooks/usePreflightReviews'
import { apiErrorStatus } from '@/lib/apiError'
import { cn } from '@/lib/utils'
import type { AnchorInput, ReviewDetail, ReviewItem, Vector3, VideoMoment } from '@/types/preflightReview'

import { ItemsPanel, type StatusFilter } from './ItemsPanel'
import {
  countOn,
  findPlate,
  itemTouchesPart,
  itemTouchesPlate,
  itemTouchesSketch,
  itemTouchesVideo,
  partKeysOf,
  placeLabelFor,
  plateKeysOf,
  timeOnVideo,
  videoKeysOf,
  videoTitle,
  carriedCounts,
  carriedText,
} from './reviewLogic'
import type { SeekRequest } from './ReviewVideoPlayer'
import { SimulationView } from './SimulationView'
import { STATUS_TEXT, formatWhen } from './reviewText'
import {
  type ResolvedCode,
  allCodes,
  groupBySubmodel,
  normalizeCode,
  objectPart,
  partCodeLabel,
  resolveCode as resolveReviewCode,
  textCites,
} from './reviewCodes'
import { PlateList, SliceView } from './SliceView'
import { NoteComposer } from './NoteComposer'
import { SketchView } from './SketchView'
import { ModelVocabulary } from './ModelVocabulary'

// three.js stays in the viewer's lazy chunk (spec 004, FR-024).
const AssemblyView = lazy(() => import('@/components/viewer/ReviewAssemblyView'))

type Tab = 'model' | 'slice' | 'simulation' | 'sketch' | 'vocabulary' | 'report'

/** "Reprend la revue X": the review this one took over, and what it still shows unchanged. */
function CarriedFrom({ review }: { review: ReviewDetail }) {
  if (!review.previous_review_id) return null
  const unchanged = carriedText(carriedCounts(review))
  return (
    <p className="text-sm text-muted-foreground" data-testid="carried-from">
      Reprend la revue{' '}
      <Link
        to="/preflight-reviews/$reviewId"
        params={{ reviewId: review.previous_review_id }}
        className="font-medium text-foreground hover:underline"
      >
        {review.previous_review_title ?? 'précédente'}
      </Link>
      {unchanged && <> · {unchanged}</>}
    </p>
  )
}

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
  // Comments (spec 015): on the model (a point on a piece, a code, or global), on a plate.
  const [commenting, setCommenting] = useState(false)
  const [draft, setDraft] = useState<{ partKey: string; position: Vector3; normal: Vector3 } | null>(null)
  const [draftCode, setDraftCode] = useState('')
  const [plateCommenting, setPlateCommenting] = useState(false)
  const [plateObject, setPlateObject] = useState('')
  const [plateLayer, setPlateLayer] = useState('')
  const [plateCode, setPlateCode] = useState('')
  // The point clicked on the plate's bed while commenting (mm), with the layer shown then.
  const [platePoint, setPlatePoint] = useState<[number, number, number] | null>(null)
  const [sketchId, setSketchId] = useState<string | null>(null)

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
    const onSketch = item.anchors.find((a) => a.sketch_entry_id)?.sketch_entry_id
    if (onSketch) setSketchId(onSketch)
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
    const note = await addNote.mutateAsync({ body, anchors: [{ video_key: key, time_s: time }] })
    setSelectedId(note.id)
    return note
  }
  const addComment = async (body: string, anchors: AnchorInput[]) => {
    const note = await addNote.mutateAsync({ body, anchors })
    setSelectedId(note.id)
    return note
  }
  const stopCommenting = () => {
    setCommenting(false)
    setDraft(null)
    setDraftCode('')
  }
  const draftPart = draft ? partsByKey.get(draft.partKey) : undefined
  const draftTarget = draftPart
    ? `${partCodeLabel(draftPart)}, au point cliqué`
    : draftCode.trim()
      ? (resolveCode(normalizeCode(draftCode))?.title ?? normalizeCode(draftCode))
      : 'toute la revue'
  const stopPlateComment = () => {
    setPlateCommenting(false)
    setPlateObject('')
    setPlateLayer('')
    setPlateCode('')
    setPlatePoint(null)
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
  const openSketch = (review.sketches ?? []).find((s) => s.id === sketchId) ?? review.sketches?.[0] ?? null
  const sketchItems = openSketch ? items.filter((i) => itemTouchesSketch(i, openSketch.id)) : items
  const vocabulary = review.model_code
    ? {
        model_code: review.model_code,
        model_name: review.model_name,
        submodels: review.submodels ?? [],
        pieces: review.parts
          .filter((p): p is typeof p & { code: string } => Boolean(p.code))
          .sort((a, b) => a.code.localeCompare(b.code)),
      }
    : null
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
        <CarriedFrom review={review} />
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
          <TabsTrigger value="sketch">Croquis</TabsTrigger>
          <TabsTrigger value="vocabulary">Vocabulaire</TabsTrigger>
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
                {canWrite && (
                  <Button
                    size="sm"
                    variant={commenting ? 'default' : 'outline'}
                    className="ml-auto"
                    aria-pressed={commenting}
                    onClick={() => (commenting ? stopCommenting() : setCommenting(true))}
                  >
                    Commenter
                  </Button>
                )}
              </div>
              {commenting && (
                <p className="text-xs text-muted-foreground" role="status">
                  Clique une pièce pour y placer ton commentaire, choisis un code, ou écris pour toute la revue.
                </p>
              )}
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
                    onPickPoint={
                      commenting
                        ? (key, position, normal) => {
                            setDraft({ partKey: key, position, normal })
                            setDraftCode(partsByKey.get(key)?.code ?? '')
                          }
                        : undefined
                    }
                    draftPoint={draft?.position ?? null}
                    onSelectPart={selectPart}
                    onSelectItem={selectItem}
                  />
                </Suspense>
              </div>
              {commenting && (
                <NoteComposer
                  target={draftTarget}
                  codes={codes}
                  code={draftCode}
                  onCodeChange={setDraftCode}
                  busy={busy}
                  onCancel={stopCommenting}
                  onSubmit={async (body, code) => {
                    const anchors: AnchorInput[] = draft
                      ? [
                          {
                            part_key: draft.partKey,
                            position: draft.position,
                            normal: draft.normal,
                            ...(code ? { code } : {}),
                          },
                        ]
                      : code
                        ? [{ code }]
                        : []
                    await addComment(body, anchors)
                    stopCommenting()
                  }}
                >
                  {draft && (
                    <button type="button" className="text-xs underline" onClick={() => setDraft(null)}>
                      Retirer le point
                    </button>
                  )}
                </NoteComposer>
              )}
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
              <ItemsPanel {...cardProps} items={partItems} kinds={['note']} hideFilters />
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
                  onPick={
                    plateCommenting
                      ? (pick) => {
                          setPlatePoint(pick.position)
                          setPlateLayer(String(pick.layer))
                          setPlateObject(pick.objectName ?? '')
                          const coded = pick.objectName ? objectPart(review, pick.objectName)?.code : null
                          if (coded) setPlateCode(coded)
                        }
                      : undefined
                  }
                  draftPoint={plateCommenting ? platePoint : null}
                />
              </div>
              <PlateList
                review={review}
                items={items}
                selectedPlateKey={plateKey}
                highlightedPlates={highlightedPlates}
                onSelectPlate={(key) => {
                  setPlateKey(key === plateKey ? null : key)
                  // A point or object picked on another plate does not carry over.
                  setPlatePoint(null)
                  setPlateObject('')
                }}
              />
            </div>
            <div className="space-y-3">
              {plateRef && canWrite && !plateCommenting && (
                <Button size="sm" variant="outline" onClick={() => setPlateCommenting(true)}>
                  Commenter cette plaque
                </Button>
              )}
              {plateRef && plateCommenting && (
                <NoteComposer
                  target={[
                    `${plateRef.file.label}, plaque ${plateRef.plate.plate_index}`,
                    plateObject && `objet ${plateObject}`,
                    plateLayer && `couche ${plateLayer}`,
                    platePoint && 'au point cliqué',
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                  codes={codes}
                  code={plateCode}
                  onCodeChange={setPlateCode}
                  busy={busy}
                  onCancel={stopPlateComment}
                  onSubmit={async (body, code) => {
                    const layer = Number.parseInt(plateLayer, 10)
                    await addComment(body, [
                      {
                        plate_key: plateRef.plate.key,
                        ...(plateObject ? { object_name: plateObject } : {}),
                        ...(platePoint ? { position: platePoint } : {}),
                        ...(layer >= 1 ? { layer } : {}),
                        ...(code ? { code } : {}),
                      },
                    ])
                    stopPlateComment()
                  }}
                >
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    {!platePoint && (
                      <p className="w-full text-muted-foreground">
                        Clique sur un objet dans la vue du plateau, ou choisis-le ici.
                      </p>
                    )}
                    <label className="flex items-center gap-1">
                      <span className="text-muted-foreground">Objet</span>
                      <select
                        aria-label="Objet de la plaque"
                        value={plateObject}
                        onChange={(e) => {
                          setPlateObject(e.target.value)
                          const coded = objectPart(review, e.target.value)?.code
                          if (coded) setPlateCode(coded)
                        }}
                        className="h-8 rounded border bg-background px-1"
                      >
                        <option value="">Toute la plaque</option>
                        {[...new Set(plateRef.plate.objects.map((o) => o.name))].map((name) => (
                          <option key={name} value={name}>
                            {name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="flex items-center gap-1">
                      <span className="text-muted-foreground">Couche</span>
                      <input
                        aria-label="Couche"
                        type="number"
                        min={1}
                        max={plateRef.plate.layer_count ?? undefined}
                        value={plateLayer}
                        onChange={(e) => setPlateLayer(e.target.value)}
                        className="h-8 w-20 rounded border bg-background px-1"
                      />
                    </label>
                    {platePoint && (
                      <button type="button" className="underline" onClick={() => setPlatePoint(null)}>
                        Retirer le point
                      </button>
                    )}
                  </div>
                </NoteComposer>
              )}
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

        <TabsContent value="sketch">
          <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_420px]">
            <SketchView
              review={review}
              items={items}
              selectedItem={selected}
              selectedSketchId={openSketch?.id ?? null}
              canWrite={canWrite}
              busy={busy}
              onSelectSketch={setSketchId}
              onSelectItem={(item) => setSelectedId(item.id)}
              onAddNote={addComment}
            />
            <ItemsPanel
              {...cardProps}
              items={sketchItems}
              scopeLabel={openSketch ? `Croquis « ${openSketch.label} »` : null}
            />
          </div>
        </TabsContent>

        <TabsContent value="vocabulary">
          {vocabulary ? (
            <ModelVocabulary vocabulary={vocabulary} onCode={focusCode} />
          ) : (
            <p className="text-sm text-muted-foreground">
              Cette revue n’a pas encore de codes : l’agent les pose avec update_preflight_review_codes.
            </p>
          )}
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
