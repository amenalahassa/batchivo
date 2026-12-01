/**
 * CataloguePriceSummary — a filament type's current store prices (spec 017).
 *
 * One line per variant: amount and currency, per-kg figure for a per-spool
 * price, the store as a link, and the day the price was seen. A price without
 * its source and date is a figure nobody can judge (Constitution VI), so both
 * are always shown.
 */

import type { CataloguePrice } from '@/types/filament-type'

interface CataloguePriceSummaryProps {
  prices?: CataloguePrice[]
  /** Compact: one line per price, for table cells. */
  compact?: boolean
}

function trimAmount(value: string): string {
  // "17.9900" -> "17.99"; never rounds, only drops trailing zeros past cents.
  const [whole, fraction = ''] = value.split('.')
  const kept = fraction.replace(/0+$/, '').padEnd(2, '0')
  return `${whole}.${kept}`
}

export function CataloguePriceSummary({ prices, compact = false }: CataloguePriceSummaryProps) {
  if (!prices || prices.length === 0) {
    return <span className="text-xs text-muted-foreground">No catalogue price</span>
  }

  return (
    <ul className={compact ? 'space-y-0.5' : 'space-y-1'} aria-label="Catalogue prices">
      {prices.map((price) => {
        const unit =
          price.unit === 'per_kg'
            ? '/kg'
            : price.net_weight_grams
              ? `/${trimAmount(price.net_weight_grams).replace(/\.00$/, '')} g`
              : ''
        const perKg =
          price.unit === 'per_spool' && price.per_kg
            ? ` (${trimAmount(price.per_kg)}/kg)`
            : ''
        return (
          <li key={price.id} className="text-xs leading-tight">
            <span className="font-medium text-foreground">
              {price.currency_code} {trimAmount(price.amount)}
              {unit}
            </span>
            <span className="text-muted-foreground">{perKg}</span>{' '}
            <span className="text-muted-foreground">{price.variant}</span>
            <span className="block text-muted-foreground">
              {price.source_url ? (
                <a
                  href={price.source_url}
                  target="_blank"
                  rel="noreferrer noopener"
                  className="underline underline-offset-2 hover:text-foreground"
                  onClick={(e) => e.stopPropagation()}
                >
                  {price.source_name}
                </a>
              ) : (
                price.source_name
              )}{' '}
              · seen {price.observed_at}
            </span>
          </li>
        )
      })}
    </ul>
  )
}
