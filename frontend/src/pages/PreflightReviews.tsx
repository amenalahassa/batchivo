/**
 * Preflight reviews: the list, then one review (spec 012).
 */
import { useParams } from '@tanstack/react-router'

import { AppLayout } from '@/components/layout/AppLayout'
import { ReviewPage } from '@/components/preflight-review/ReviewPage'
import { ReviewsList } from '@/components/preflight-review/ReviewsList'

export function PreflightReviewsPage() {
  return (
    <AppLayout>
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold">Revues preflight</h1>
        <p className="text-sm text-muted-foreground">
          Chaque analyse preflight, avec ses constats posés sur le modèle et sur les plaques tranchées.
        </p>
        <ReviewsList />
      </div>
    </AppLayout>
  )
}

export function PreflightReviewDetailPage() {
  const { reviewId } = useParams({ from: '/preflight-reviews/$reviewId' })
  return (
    <AppLayout>
      <ReviewPage reviewId={reviewId} />
    </AppLayout>
  )
}
