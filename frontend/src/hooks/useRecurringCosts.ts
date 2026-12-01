import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { recurringCostsApi } from '@/lib/api/recurringCosts'
import type {
  RecurringCost,
  RecurringCostCreate,
  RecurringCostList,
  RecurringCostSupersede,
} from '@/types/pricing'

export const recurringCostKeys = {
  list: (includeHistory: boolean) => ['pricing', 'recurring-costs', includeHistory] as const,
}

/** The tenant's recurring costs and what they add to overhead today. */
export function useRecurringCosts(includeHistory = false) {
  const query = useQuery<RecurringCostList>({
    queryKey: recurringCostKeys.list(includeHistory),
    queryFn: () => recurringCostsApi.list({ includeHistory }),
  })
  return {
    costs: query.data?.costs ?? [],
    overhead: query.data?.overhead,
    isLoading: query.isLoading,
    error: query.error,
  }
}

/**
 * Record, change or end a recurring cost.
 *
 * Every write invalidates every cached cost: a subscription reaches the
 * overhead line of every item absorbed per machine-hour.
 */
export function useRecurringCostMutations() {
  const queryClient = useQueryClient()
  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['pricing'] })
    queryClient.invalidateQueries({ queryKey: ['products'] })
    queryClient.invalidateQueries({ queryKey: ['models'] })
  }

  const create = useMutation<RecurringCost, Error, RecurringCostCreate>({
    mutationFn: (body) => recurringCostsApi.create(body),
    onSuccess: invalidate,
  })
  const supersede = useMutation<
    RecurringCost,
    Error,
    { costId: string; body: RecurringCostSupersede }
  >({
    mutationFn: ({ costId, body }) => recurringCostsApi.supersede(costId, body),
    onSuccess: invalidate,
  })
  const end = useMutation<RecurringCost, Error, { costId: string; effectiveTo: string }>({
    mutationFn: ({ costId, effectiveTo }) => recurringCostsApi.end(costId, effectiveTo),
    onSuccess: invalidate,
  })

  return {
    createAsync: create.mutateAsync,
    supersedeAsync: supersede.mutateAsync,
    endAsync: end.mutateAsync,
    isSaving: create.isPending || supersede.isPending || end.isPending,
    error: create.error ?? supersede.error ?? end.error,
  }
}
