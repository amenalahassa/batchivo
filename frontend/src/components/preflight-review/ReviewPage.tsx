/**
 * One Preflight review (spec 012): the model in 3D, the sliced plates and the
 * report, with every finding, suggestion and question anchored where it
 * applies, answered, accepted or rejected in place.
 *
 * One selection drives both views: choosing an item highlights its parts,
 * opens a plate it sits on, and expands its thread.
 */
import { Suspense, lazy, useMemo, useState } from 'react'
import { Link } from '@tanstack/react-router'

import { useIdeaRoles } from '@/components/ideas/useIdeaRoles'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useDecideItem, usePreflightReview, useReplyToItem } from '@/hooks/usePreflightReviews'
import { apiErrorStatus } from '@/lib/apiError'
import { cn } from '@/lib/utils'
import type { ReviewDetail, ReviewItem } from '@/types/preflightReview'

import { ItemsPanel, type StatusFilter } from './ItemsPanel'
import {
  countOn,
  findPlate,
  itemTouchesPart,
  itemTouchesPlate,
  partKeysOf,
  placeLabelFor,
  plateKeysOf,
} from './reviewLogic'
import { STATUS_TEXT, formatWhen } from './reviewText'
import { PlateList, SliceView } from './SliceView'

// three.js stays in the viewer's lazy chunk (spec 004, FR-024).
const AssemblyView = lazy(() => import('@/components/viewer/ReviewAssemblyView'))

type Tab = 'model' | 'slice' | 'report'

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
    </dl>
  )
}

export function ReviewPage({ reviewId }: { reviewId: string }) {
  const { canWrite } = useIdeaRoles()
  const { review, isLoading, error } = usePreflightReview(reviewId)
  const reply = useReplyToItem(reviewId)
  const decide = useDecideItem(reviewId)

  const [tab, setTab] = useState<Tab>('model')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [partKey, setPartKey] = useState<string | null>(null)
  const [plateKey, setPlateKey] = useState<string | null>(null)
  const [standalone, setStandalone] = useState<string | null>(null)
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')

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
  }

  const selectPart = (key: string) => {
    const next = key === partKey ? null : key
    setPartKey(next)
    if (next && selected && !itemTouchesPart(selected, next)) setSelectedId(null)
  }

  const onReply = (item: ReviewItem, body: string) => reply.mutateAsync({ itemId: item.id, body })
  const onDecide = (item: ReviewItem, status: ReviewItem['status'], reason?: string) =>
    decide.mutateAsync({ itemId: item.id, status, reason })
  const busy = reply.isPending || decide.isPending
  const cardProps = {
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

  const partItems = partKey ? items.filter((i) => itemTouchesPart(i, partKey)) : items
  const plateItems = plateKey ? items.filter((i) => itemTouchesPlate(i, plateKey)) : items
  const plateRef = findPlate(review, plateKey)
  const highlightedPlates = new Set(plateKeysOf(selected))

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
        <p className="text-xs text-muted-foreground">
          Publiée le {formatWhen(review.created_at)}
          {review.created_by && ` par ${review.created_by.name}`}
        </p>
      </header>

      <Tabs value={tab} onValueChange={(v) => setTab(v as Tab)}>
        <TabsList>
          <TabsTrigger value="model">Modèle 3D</TabsTrigger>
          <TabsTrigger value="slice">Tranchage</TabsTrigger>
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
                    {p.label}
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
                    onSelectPart={selectPart}
                    onSelectItem={selectItem}
                  />
                </Suspense>
              </div>
              <ul className="flex flex-wrap gap-1" aria-label="Unités d’impression">
                {shownParts.map((p) => {
                  const open = countOn(items, (i) => i.status === 'open' && itemTouchesPart(i, p.key))
                  return (
                    <li key={p.key}>
                      <button
                        type="button"
                        aria-pressed={partKey === p.key}
                        onClick={() => selectPart(p.key)}
                        title={p.members.join(', ')}
                        className={cn(
                          'rounded-full border px-2 py-0.5 text-xs',
                          partKey === p.key ? 'border-primary bg-primary text-primary-foreground' : 'hover:bg-muted',
                          selected && itemTouchesPart(selected, p.key) && partKey !== p.key && 'border-amber-500'
                        )}
                      >
                        {p.label}
                        {open > 0 && <span className="ml-1 font-semibold">· {open}</span>}
                      </button>
                    </li>
                  )
                })}
              </ul>
            </div>
            <div className="space-y-4">
              <ItemsPanel
                {...cardProps}
                items={partItems}
                kinds={['finding']}
                scopeLabel={partKey ? (partsByKey.get(partKey)?.label ?? partKey) : null}
                onClearScope={() => setPartKey(null)}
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
            <div className="space-y-3">
              <div className="h-[60vh] min-h-[360px] overflow-hidden rounded-lg border bg-muted/30 lg:sticky lg:top-2 lg:z-10">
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

        <TabsContent value="report">
          {review.report_md ? (
            <pre className="whitespace-pre-wrap rounded-lg border bg-card p-4 text-sm">{review.report_md}</pre>
          ) : (
            <p className="text-sm text-muted-foreground">Pas de rapport joint.</p>
          )}
        </TabsContent>
      </Tabs>
    </div>
  )
}
