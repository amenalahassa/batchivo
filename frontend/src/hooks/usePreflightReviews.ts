/**
 * Preflight reviews with TanStack Query (spec 012).
 *
 * Meshes and toolpaths are parsed in the spec 004 worker and cached for the
 * session: a review's files never change once uploaded.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { preflightReviewsApi } from '@/lib/api/preflightReviews'
import { parseInWorker } from '@/lib/viewer/parseInWorker'
import type { DecisionInput, NoteInput, VideoMoment } from '@/types/preflightReview'

export const reviewKeys = {
  list: (params: { idea_id?: string; model_id?: string }) => ['preflight-reviews', params] as const,
  detail: (reviewId: string) => ['preflight-review', reviewId] as const,
  mesh: (reviewId: string, key: string) => ['preflight-review-mesh', reviewId, key] as const,
  plate: (reviewId: string, fileKey: string, plate: number) =>
    ['preflight-review-plate', reviewId, fileKey, plate] as const,
  plateImage: (reviewId: string, plateId: string) =>
    ['preflight-review-plate-image', reviewId, plateId] as const,
  video: (reviewId: string, key: string) => ['preflight-review-video', reviewId, key] as const,
  vocabulary: (modelId: string) => ['preflight-model-vocabulary', modelId] as const,
}

export function usePreflightReviews(params: { idea_id?: string; model_id?: string } = {}) {
  const query = useQuery({
    queryKey: reviewKeys.list(params),
    queryFn: () => preflightReviewsApi.list(params),
  })
  return { reviews: query.data?.items ?? [], isLoading: query.isLoading, error: query.error }
}

export function usePreflightReview(reviewId: string) {
  const query = useQuery({
    queryKey: reviewKeys.detail(reviewId),
    queryFn: () => preflightReviewsApi.get(reviewId),
  })
  return { review: query.data ?? null, isLoading: query.isLoading, error: query.error }
}

function useReviewChanged(reviewId: string) {
  const queryClient = useQueryClient()
  return () => {
    queryClient.invalidateQueries({ queryKey: reviewKeys.detail(reviewId) })
    queryClient.invalidateQueries({ queryKey: ['preflight-reviews'] })
  }
}

export function useReplyToItem(reviewId: string) {
  const changed = useReviewChanged(reviewId)
  return useMutation({
    mutationFn: ({ itemId, body, at }: { itemId: string; body: string; at?: VideoMoment }) =>
      preflightReviewsApi.reply(reviewId, itemId, body, at),
    onSuccess: changed,
  })
}

export function useDecideItem(reviewId: string) {
  const changed = useReviewChanged(reviewId)
  return useMutation({
    mutationFn: ({ itemId, ...data }: DecisionInput & { itemId: string }) =>
      preflightReviewsApi.decide(reviewId, itemId, data),
    onSuccess: changed,
  })
}

/** Query options of a part's mesh, parsed off the main thread (for `useQueries`). */
export function reviewMeshQuery(reviewId: string, key: string) {
  return {
    queryKey: reviewKeys.mesh(reviewId, key),
    queryFn: async () => {
      const buffer = await preflightReviewsApi.partFile(reviewId, key)
      return parseInWorker(buffer, `${key}.stl`)
    },
    staleTime: Infinity,
    gcTime: 30 * 60 * 1000,
    retry: false,
  }
}

/** A plate's toolpaths, read from its sliced file off the main thread. */
export function useReviewPlateToolpath(
  reviewId: string,
  fileKey: string,
  plate: number,
  enabled: boolean
) {
  return useQuery({
    queryKey: reviewKeys.plate(reviewId, fileKey, plate),
    queryFn: async () => {
      const buffer = await preflightReviewsApi.sliceFile(reviewId, fileKey)
      return parseInWorker(buffer, `${fileKey}.gcode.3mf`, plate)
    },
    enabled,
    staleTime: Infinity,
    gcTime: 10 * 60 * 1000,
    retry: false,
  })
}

export function usePlateImage(reviewId: string, plateId: string, enabled: boolean) {
  const query = useQuery({
    queryKey: reviewKeys.plateImage(reviewId, plateId),
    queryFn: () => preflightReviewsApi.plateImage(reviewId, plateId),
    enabled,
    staleTime: Infinity,
    retry: false,
  })
  return { blob: query.data, isError: query.isError }
}

/** Add a note: on a video moment (spec 013), a piece, a plate, a sketch or the whole review (015). */
export function useAddNote(reviewId: string) {
  const changed = useReviewChanged(reviewId)
  return useMutation({
    mutationFn: (note: NoteInput) => preflightReviewsApi.addNote(reviewId, note),
    onSuccess: changed,
  })
}

/** How a model's parts are named (spec 015); `vocabulary` stays null when it has no coded review. */
export function useModelVocabulary(modelId: string) {
  const query = useQuery({
    queryKey: reviewKeys.vocabulary(modelId),
    queryFn: () => preflightReviewsApi.vocabulary(modelId),
    retry: false,
  })
  return { vocabulary: query.data ?? null, isLoading: query.isLoading }
}

/** A simulation video as a blob, fetched with the signed-in client (seekable once loaded). */
export function useReviewVideo(reviewId: string, key: string | null) {
  const query = useQuery({
    queryKey: reviewKeys.video(reviewId, key ?? ''),
    queryFn: () => preflightReviewsApi.videoFile(reviewId, key as string),
    enabled: Boolean(key),
    staleTime: Infinity,
    gcTime: 10 * 60 * 1000,
    retry: false,
  })
  return { blob: query.data, isLoading: query.isLoading, isError: query.isError }
}

/** A video's poster image, when the agent uploaded one. */
export function useReviewVideoPoster(reviewId: string, key: string, enabled: boolean) {
  const query = useQuery({
    queryKey: [...reviewKeys.video(reviewId, key), 'poster'],
    queryFn: () => preflightReviewsApi.videoPoster(reviewId, key),
    enabled,
    staleTime: Infinity,
    retry: false,
  })
  return query.data
}
