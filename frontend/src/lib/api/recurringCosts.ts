import { apiClient } from '../api'
import type {
  RecurringCost,
  RecurringCostCreate,
  RecurringCostList,
  RecurringCostSupersede,
} from '@/types/pricing'

/**
 * Recurring business costs (spec 018): subscriptions and licences whose monthly
 * sum joins the overhead pool absorbed per machine-hour.
 *
 * Amounts are decimal strings and stay strings (Constitution IV). Writes need
 * admin or owner, and none edits a version in place: a change of price is a
 * new version from a date.
 */
export const recurringCostsApi = {
  list: async (params: { includeHistory?: boolean; asOf?: string } = {}) => {
    const query = new URLSearchParams()
    if (params.includeHistory) query.set('include_history', 'true')
    if (params.asOf) query.set('as_of', params.asOf)
    const suffix = query.toString() ? `?${query.toString()}` : ''
    return apiClient.get<RecurringCostList>(`/api/v1/recurring-costs${suffix}`)
  },

  create: async (body: RecurringCostCreate): Promise<RecurringCost> => {
    return apiClient.post<RecurringCost>('/api/v1/recurring-costs', body)
  },

  supersede: async (costId: string, body: RecurringCostSupersede): Promise<RecurringCost> => {
    return apiClient.post<RecurringCost>(`/api/v1/recurring-costs/${costId}/supersede`, body)
  },

  end: async (costId: string, effectiveTo: string): Promise<RecurringCost> => {
    return apiClient.post<RecurringCost>(`/api/v1/recurring-costs/${costId}/end`, {
      effective_to: effectiveTo,
    })
  },
}
