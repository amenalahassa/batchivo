/**
 * Preflight reviews, newest first (spec 012, FR-002): all of them, or those of
 * one idea or model (the idea page's "Revues preflight" tab).
 */
import { Link } from '@tanstack/react-router'

import { usePreflightReviews } from '@/hooks/usePreflightReviews'

import { formatWhen } from './reviewText'

export function ReviewsList({ ideaId, modelId }: { ideaId?: string; modelId?: string }) {
  const { reviews, isLoading, error } = usePreflightReviews({ idea_id: ideaId, model_id: modelId })
  if (isLoading) return <p className="text-sm text-muted-foreground">Chargement…</p>
  if (error) return <p className="text-sm text-destructive">Les revues n’ont pas pu être chargées.</p>
  if (reviews.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        Aucune revue preflight. L’agent preflight en publie une avec l’outil MCP
        <code className="mx-1 rounded bg-muted px-1">publish_preflight_review</code>.
      </p>
    )
  }
  return (
    <ul className="space-y-2">
      {reviews.map((r) => (
        <li key={r.id}>
          <Link
            to="/preflight-reviews/$reviewId"
            params={{ reviewId: r.id }}
            className="block rounded-lg border bg-card p-3 hover:border-primary"
          >
            <span className="block font-medium">
              {r.model_code && <span className="mr-1 rounded bg-muted px-1 font-mono text-xs">{r.model_code}</span>}
              {r.title}
            </span>
            {r.source_label && <span className="block text-xs text-muted-foreground">{r.source_label}</span>}
            <span className="mt-1 block text-xs">
              {r.counts.open} ouvert(s) · {r.counts.accepted} validé(s) · {r.counts.rejected} rejeté(s) ·{' '}
              <span className="text-muted-foreground">{formatWhen(r.created_at)}</span>
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}
