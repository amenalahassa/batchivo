/**
 * RecurringCostsSettings — business subscriptions absorbed into overhead (spec 018).
 *
 * A software subscription billed every month is part of what each print-hour
 * costs. Recorded here with its own currency and provenance, its monthly sum
 * joins the overhead pool spread over the expected machine-hours, and every
 * cost breakdown shows it as its own "business subscriptions" line.
 *
 * Nothing is edited in place (Constitution VI): changing a price records a new
 * version from a date, and ending a cost closes it on a date. Past costs keep
 * the price that was in force.
 */

import { useState } from 'react'
import { AlertCircle, Loader2, Repeat } from 'lucide-react'

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useRecurringCostMutations, useRecurringCosts } from '@/hooks/useRecurringCosts'
import { apiErrorDetail } from '@/lib/apiError'
import type { RecurringCost, RecurringPeriod, RecurringProvenance } from '@/types/pricing'

const AMOUNT = /^\d+(\.\d{1,4})?$/
const CURRENCY = /^[A-Za-z]{3}$/

function todayIso(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

interface Props {
  /** Admin or owner: a subscription is a monetary input to every price. */
  canEdit?: boolean
}

interface Draft {
  name: string
  amount: string
  currency_code: string
  period: RecurringPeriod
  provenance: RecurringProvenance
  effective_from: string
}

function emptyDraft(currency: string): Draft {
  return {
    name: '',
    amount: '',
    currency_code: currency,
    period: 'monthly',
    provenance: 'observed',
    effective_from: todayIso(),
  }
}

function draftProblem(draft: Draft): string | null {
  if (!draft.name.trim()) return 'Name what is paid for'
  if (!AMOUNT.test(draft.amount.trim()) || /^0+(\.0+)?$/.test(draft.amount.trim()))
    return 'Enter an amount above zero, with at most four decimals'
  if (!CURRENCY.test(draft.currency_code.trim())) return 'Enter a three-letter currency code'
  if (!draft.effective_from) return 'Enter the first day it is paid'
  return null
}

const selectClass =
  'flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm'

export function RecurringCostsSettings({ canEdit = false }: Props) {
  const { costs, overhead, isLoading, error } = useRecurringCosts()
  const { createAsync, supersedeAsync, endAsync, isSaving, error: saveError } =
    useRecurringCostMutations()
  const books = overhead?.books_currency ?? ''
  const [draft, setDraft] = useState<Draft | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [changing, setChanging] = useState<{ cost: RecurringCost; amount: string; from: string } | null>(
    null,
  )

  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center py-8">
          <Loader2 className="h-6 w-6 animate-spin" />
        </CardContent>
      </Card>
    )
  }

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertCircle className="h-4 w-4" />
        <AlertTitle>Error</AlertTitle>
        <AlertDescription>Failed to load business subscriptions</AlertDescription>
      </Alert>
    )
  }

  const save = async () => {
    if (!draft) return
    const found = draftProblem(draft)
    setProblem(found)
    if (found) return
    await createAsync({
      ...draft,
      name: draft.name.trim(),
      amount: draft.amount.trim(),
      currency_code: draft.currency_code.trim().toUpperCase(),
    })
    setDraft(null)
  }

  const saveChange = async () => {
    if (!changing) return
    if (!AMOUNT.test(changing.amount.trim())) {
      setProblem('Enter an amount above zero, with at most four decimals')
      return
    }
    setProblem(null)
    await supersedeAsync({
      costId: changing.cost.id,
      body: { effective_from: changing.from, amount: changing.amount.trim() },
    })
    setChanging(null)
  }

  const byId = new Map(overhead?.items.map((item) => [item.cost_id, item]) ?? [])

  return (
    <Card data-testid="recurring-costs-settings">
      <CardHeader>
        <div className="flex items-center gap-2">
          <Repeat className="h-5 w-5" />
          <CardTitle>Business subscriptions</CardTitle>
        </div>
        <CardDescription>
          Software and services the business pays for every month or year. Their monthly total
          joins the overhead pool and is spread over your expected machine-hours, shown on every
          cost as its own &ldquo;business subscriptions&rdquo; line. A change of price starts a
          new version from a date; past costs keep the price that was in force.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {overhead && (
          <div className="rounded-md border p-3 text-sm" data-testid="recurring-summary">
            <p>
              Adds <strong>{books} {overhead.monthly_total}</strong> a month
              {overhead.rate_per_machine_hour !== null && (
                <>
                  {' '}
                  — <strong>{books} {overhead.rate_per_machine_hour}</strong> per machine-hour over{' '}
                  {overhead.expected_monthly_machine_hours} expected hours
                </>
              )}
              .
            </p>
            {!overhead.absorbed && costs.length > 0 && (
              <p className="text-muted-foreground" data-testid="recurring-not-absorbed">
                Not reaching prices yet: overhead must be absorbed per machine-hour, with an
                expected monthly capacity, in the pricing policy above.
              </p>
            )}
          </div>
        )}

        {(overhead?.incomplete_reasons.length ?? 0) > 0 && (
          <Alert data-testid="recurring-incomplete">
            <AlertCircle className="h-4 w-4" />
            <AlertTitle>Some subscriptions are not in the overhead</AlertTitle>
            <AlertDescription>
              <ul className="list-disc pl-4">
                {overhead?.incomplete_reasons.map((reason) => <li key={reason}>{reason}</li>)}
              </ul>
            </AlertDescription>
          </Alert>
        )}

        {saveError && (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" />
            <AlertTitle>Not saved</AlertTitle>
            <AlertDescription>{apiErrorDetail(saveError)}</AlertDescription>
          </Alert>
        )}

        {problem && (
          <p className="text-sm text-destructive" role="alert">
            {problem}
          </p>
        )}

        {costs.length === 0 ? (
          <p className="text-sm text-muted-foreground">No business subscriptions recorded.</p>
        ) : (
          <ul className="divide-y rounded-md border" data-testid="recurring-list">
            {costs.map((cost) => {
              const inForce = byId.get(cost.id)
              return (
                <li key={cost.id} className="space-y-2 p-3 text-sm">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="font-medium">{cost.name}</p>
                      <p className="text-muted-foreground">
                        {cost.currency_code} {cost.amount} per{' '}
                        {cost.period === 'yearly' ? 'year' : 'month'} · {cost.provenance} · since{' '}
                        {cost.effective_from}
                        {inForce?.monthly_books && cost.currency_code !== books
                          ? ` · ${books} ${inForce.monthly_books}/month`
                          : ''}
                      </p>
                    </div>
                    {canEdit && (
                      <div className="flex gap-2">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            setChanging({ cost, amount: cost.amount, from: todayIso() })
                          }
                        >
                          Change price
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={isSaving}
                          onClick={() => endAsync({ costId: cost.id, effectiveTo: todayIso() })}
                        >
                          End today
                        </Button>
                      </div>
                    )}
                  </div>
                  {changing?.cost.id === cost.id && (
                    <div className="flex flex-wrap items-end gap-2">
                      <div>
                        <Label htmlFor="change-amount">New amount ({cost.currency_code})</Label>
                        <Input
                          id="change-amount"
                          inputMode="decimal"
                          value={changing.amount}
                          onChange={(e) => setChanging({ ...changing, amount: e.target.value })}
                        />
                      </div>
                      <div>
                        <Label htmlFor="change-from">From</Label>
                        <Input
                          id="change-from"
                          type="date"
                          value={changing.from}
                          onChange={(e) => setChanging({ ...changing, from: e.target.value })}
                        />
                      </div>
                      <Button size="sm" disabled={isSaving} onClick={saveChange}>
                        Save new price
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => setChanging(null)}>
                        Cancel
                      </Button>
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        )}

        {canEdit && !draft && (
          <Button variant="outline" onClick={() => setDraft(emptyDraft(books))}>
            Add a subscription
          </Button>
        )}

        {canEdit && draft && (
          <div className="grid gap-3 rounded-md border p-3 sm:grid-cols-2" data-testid="recurring-form">
            <div className="sm:col-span-2">
              <Label htmlFor="recurring-name">What is paid for</Label>
              <Input
                id="recurring-name"
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              />
            </div>
            <div>
              <Label htmlFor="recurring-amount">Amount billed</Label>
              <Input
                id="recurring-amount"
                inputMode="decimal"
                value={draft.amount}
                onChange={(e) => setDraft({ ...draft, amount: e.target.value })}
              />
            </div>
            <div>
              <Label htmlFor="recurring-currency">Currency</Label>
              <Input
                id="recurring-currency"
                value={draft.currency_code}
                onChange={(e) => setDraft({ ...draft, currency_code: e.target.value })}
              />
            </div>
            <div>
              <Label htmlFor="recurring-period">Billed</Label>
              <select
                id="recurring-period"
                className={selectClass}
                value={draft.period}
                onChange={(e) => setDraft({ ...draft, period: e.target.value as RecurringPeriod })}
              >
                <option value="monthly">Every month</option>
                <option value="yearly">Every year</option>
              </select>
            </div>
            <div>
              <Label htmlFor="recurring-provenance">Where the figure comes from</Label>
              <select
                id="recurring-provenance"
                className={selectClass}
                value={draft.provenance}
                onChange={(e) =>
                  setDraft({ ...draft, provenance: e.target.value as RecurringProvenance })
                }
              >
                <option value="observed">An invoice or price page (observed)</option>
                <option value="policy">A decision (policy)</option>
                <option value="assumed">An estimate (assumed)</option>
              </select>
            </div>
            <div>
              <Label htmlFor="recurring-from">First day paid</Label>
              <Input
                id="recurring-from"
                type="date"
                value={draft.effective_from}
                onChange={(e) => setDraft({ ...draft, effective_from: e.target.value })}
              />
            </div>
            <div className="flex items-end gap-2 sm:col-span-2">
              <Button disabled={isSaving} onClick={save}>
                {isSaving && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                Save subscription
              </Button>
              <Button variant="ghost" onClick={() => setDraft(null)}>
                Cancel
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  )
}
