/**
 * Preflight reviews API (spec 012, contracts/api.md).
 *
 * Meshes, sliced files and plate images are private to the shop: they are
 * fetched with the signed-in client, never through a public URL.
 */
import { apiClient } from '@/lib/api'
import type {
  DecisionInput,
  ReviewDetail,
  ReviewEvent,
  ReviewItem,
  ReviewList,
  Severity,
  VideoMoment,
} from '@/types/preflightReview'

const BASE = '/api/v1/preflight-reviews'

export const preflightReviewsApi = {
  list: (params: { idea_id?: string; model_id?: string } = {}) =>
    apiClient.get<ReviewList>(BASE, { params }),

  get: (reviewId: string) => apiClient.get<ReviewDetail>(`${BASE}/${reviewId}`),

  reply: (reviewId: string, itemId: string, body: string, at?: VideoMoment) =>
    apiClient.post<ReviewEvent>(`${BASE}/${reviewId}/items/${itemId}/replies`, { body, ...at }),

  addNote: (reviewId: string, body: string, at?: VideoMoment, severity?: Severity) =>
    apiClient.post<ReviewItem>(`${BASE}/${reviewId}/notes`, {
      body,
      severity,
      anchors: at ? [at] : [],
    }),

  videoFile: (reviewId: string, key: string) =>
    apiClient.get<Blob>(`${BASE}/${reviewId}/videos/${encodeURIComponent(key)}/file`, {
      responseType: 'blob',
    }),

  videoPoster: (reviewId: string, key: string) =>
    apiClient.get<Blob>(`${BASE}/${reviewId}/videos/${encodeURIComponent(key)}/poster`, {
      responseType: 'blob',
    }),

  decide: (reviewId: string, itemId: string, data: DecisionInput) =>
    apiClient.post<ReviewItem>(`${BASE}/${reviewId}/items/${itemId}/decision`, data),

  partFile: (reviewId: string, key: string) =>
    apiClient.get<ArrayBuffer>(`${BASE}/${reviewId}/parts/${encodeURIComponent(key)}/file`, {
      responseType: 'arraybuffer',
    }),

  sliceFile: (reviewId: string, key: string) =>
    apiClient.get<ArrayBuffer>(`${BASE}/${reviewId}/slice-files/${encodeURIComponent(key)}/file`, {
      responseType: 'arraybuffer',
    }),

  plateImage: (reviewId: string, plateId: string) =>
    apiClient.get<Blob>(`${BASE}/${reviewId}/plates/${plateId}/image`, { responseType: 'blob' }),
}
