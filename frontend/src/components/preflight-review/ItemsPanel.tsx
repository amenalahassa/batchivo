/**
 * A review's items grouped by kind, with counts by status (spec 012, FR-014).
 *
 * The list can be narrowed to the selected part or plate and to a status;
 * choosing an item selects it everywhere (pins, highlighted parts, plate).
 */
import { useState } from 'react'

import { cn } from '@/lib/utils'
import type { ItemKind, ItemStatus, ReviewItem } from '@/types/preflightReview'

import { ItemCard, type ItemCardProps } from './ItemCard'
import { KIND_ORDER, answeredFindings, itemsOfKind } from './reviewLogic'
import { KIND_TEXT, STATUS_TEXT } from './reviewText'

export type StatusFilter = ItemStatus | 'all'

interface ItemsPanelProps
  extends Pick<ItemCardProps, | 'canWrite'
    | 'placeLabel'
    | 'onReply'
    | 'onDecide'
    | 'busy'
    | 'videoMoment'
    | 'onSeek'
    | 'resolveCode'
    | 'onCode'> {
  items: ReviewItem[]
  /** All items of the review, to name the findings a suggestion answers. */
  allItems: ReviewItem[]
  selectedId: string | null
  onSelect: (item: ReviewItem | null) => void
  /** Shown above the list when it is narrowed, with a way to widen it. */
  scopeLabel?: string | null
  onClearScope?: () => void
  kinds?: ItemKind[]
  /** Hide the status filter row (a second panel on the same screen). */
  hideFilters?: boolean
  /** Status filter shared by several panels; internal when absent. */
  status?: StatusFilter
  onStatusChange?: (status: StatusFilter) => void
}

export function ItemsPanel({
  items,
  allItems,
  selectedId,
  onSelect,
  scopeLabel,
  onClearScope,
  kinds = KIND_ORDER,
  hideFilters = false,
  status: sharedStatus,
  onStatusChange,
  ...card
}: ItemsPanelProps) {
  const [ownStatus, setOwnStatus] = useState<StatusFilter>('all')
  const status = sharedStatus ?? ownStatus
  const setStatus = onStatusChange ?? setOwnStatus
  const shown = status === 'all' ? items : items.filter((i) => i.status === status)

  return (
    <section aria-label="Retours de l’analyse" className="space-y-4">
      <div className={cn('flex flex-wrap items-center gap-2 text-xs', hideFilters && 'hidden')}>
        {(['all', 'open', 'accepted', 'rejected'] as StatusFilter[]).map((s) => (
          <button
            key={s}
            type="button"
            aria-pressed={status === s}
            onClick={() => setStatus(s)}
            className={cn(
              'rounded-full border px-2 py-0.5',
              status === s ? 'border-primary bg-primary text-primary-foreground' : 'hover:bg-muted'
            )}
          >
            {s === 'all' ? 'Tous' : STATUS_TEXT[s]} ({s === 'all' ? items.length : items.filter((i) => i.status === s).length})
          </button>
        ))}
        {scopeLabel && (
          <span className="ml-auto inline-flex items-center gap-1 rounded bg-muted px-2 py-0.5">
            Sur : {scopeLabel}
            {onClearScope && (
              <button type="button" className="underline" onClick={onClearScope}>
                tout afficher
              </button>
            )}
          </span>
        )}
      </div>
      {kinds.map((kind) => {
        const ofKind = itemsOfKind(shown, kind)
        const total = itemsOfKind(items, kind)
        if (total.length === 0) return null
        const open = total.filter((i) => i.status === 'open').length
        return (
          <div key={kind} className="space-y-2">
            <h3 className="text-sm font-semibold">
              {KIND_TEXT[kind].many}{' '}
              <span className="font-normal text-muted-foreground">
                · {open} ouvert{open > 1 ? 's' : ''} sur {total.length}
              </span>
            </h3>
            {ofKind.length === 0 ? (
              <p className="text-xs text-muted-foreground">Aucun avec ce statut.</p>
            ) : (
              ofKind.map((item) => (
                <ItemCard
                  key={item.id}
                  item={item}
                  selected={item.id === selectedId}
                  answers={item.kind === 'suggestion' ? answeredFindings(allItems, item) : []}
                  onSelect={(chosen) => onSelect(chosen.id === selectedId ? null : chosen)}
                  {...card}
                />
              ))
            )}
          </div>
        )
      })}
    </section>
  )
}
