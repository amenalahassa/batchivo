/**
 * RecurringCostsSettings tests (spec 018): business subscriptions in overhead.
 */

import type { ReactNode } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { recurringCostsApi } from '@/lib/api/recurringCosts'
import type { RecurringCostList } from '@/types/pricing'
import { RecurringCostsSettings } from './RecurringCostsSettings'

vi.mock('@/lib/api/recurringCosts', () => ({
  recurringCostsApi: {
    list: vi.fn(),
    create: vi.fn(),
    supersede: vi.fn(),
    end: vi.fn(),
  },
}))

const mocked = vi.mocked(recurringCostsApi)

function listing(overrides: Partial<RecurringCostList['overhead']> = {}): RecurringCostList {
  return {
    costs: [
      {
        id: 'cost-1',
        series_id: 'cost-1',
        name: 'Tooling subscription',
        amount: '100.0000',
        currency_code: 'USD',
        period: 'monthly',
        monthly_amount: '100',
        provenance: 'observed',
        effective_from: '2026-12-01',
        effective_to: null,
        is_current: true,
        notes: null,
      },
    ],
    overhead: {
      as_of: '2026-12-01',
      books_currency: 'CAD',
      items: [
        {
          cost_id: 'cost-1',
          series_id: 'cost-1',
          name: 'Tooling subscription',
          amount: '100.0000',
          currency_code: 'USD',
          period: 'monthly',
          monthly_amount: '100',
          monthly_books: '137.00',
          fx_rate: '1.37',
          fx_note: null,
          provenance: 'observed',
          effective_from: '2026-12-01',
          reasons: [],
        },
      ],
      monthly_total: '137.00',
      overhead_method: 'per_machine_hour',
      expected_monthly_machine_hours: '80',
      rate_per_machine_hour: '1.7125',
      absorbed: true,
      incomplete_reasons: [],
      ...overrides,
    },
  }
}

function renderPanel(node: ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={queryClient}>{node}</QueryClientProvider>)
}

describe('RecurringCostsSettings', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocked.list.mockResolvedValue(listing())
  })

  it('shows each subscription and what it adds per machine-hour', async () => {
    renderPanel(<RecurringCostsSettings />)

    expect(await screen.findByText('Tooling subscription')).toBeInTheDocument()
    expect(screen.getByTestId('recurring-summary')).toHaveTextContent('CAD 137.00')
    expect(screen.getByTestId('recurring-summary')).toHaveTextContent('CAD 1.7125')
    expect(screen.getByText(/CAD 137.00\/month/)).toBeInTheDocument()
  })

  it('says when the overhead method keeps subscriptions out of prices', async () => {
    mocked.list.mockResolvedValue(
      listing({ absorbed: false, rate_per_machine_hour: null, overhead_method: 'percentage' }),
    )
    renderPanel(<RecurringCostsSettings />)
    expect(await screen.findByTestId('recurring-not-absorbed')).toBeInTheDocument()
  })

  it('reports a subscription with no exchange rate instead of hiding it', async () => {
    mocked.list.mockResolvedValue(
      listing({ incomplete_reasons: ['Tooling subscription: no exchange rate from USD to CAD'] }),
    )
    renderPanel(<RecurringCostsSettings />)
    expect(await screen.findByTestId('recurring-incomplete')).toHaveTextContent('USD to CAD')
  })

  it('offers no writes to someone who may not edit', async () => {
    renderPanel(<RecurringCostsSettings canEdit={false} />)
    await screen.findByText('Tooling subscription')
    expect(screen.queryByRole('button', { name: /Add a subscription/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Change price/ })).not.toBeInTheDocument()
  })

  it('records a new subscription with the amount as a decimal string', async () => {
    mocked.create.mockResolvedValue(listing().costs[0])
    renderPanel(<RecurringCostsSettings canEdit />)

    await userEvent.click(await screen.findByRole('button', { name: /Add a subscription/ }))
    await userEvent.type(screen.getByLabelText(/What is paid for/), 'Design suite')
    await userEvent.type(screen.getByLabelText(/Amount billed/), '240.00')
    await userEvent.selectOptions(screen.getByLabelText(/Billed/), 'yearly')
    await userEvent.click(screen.getByRole('button', { name: /Save subscription/ }))

    await waitFor(() => expect(mocked.create).toHaveBeenCalled())
    const [body] = mocked.create.mock.calls[0]
    expect(body).toMatchObject({
      name: 'Design suite',
      amount: '240.00',
      currency_code: 'CAD',
      period: 'yearly',
      provenance: 'observed',
    })
  })

  it('refuses an amount of zero without calling the API', async () => {
    renderPanel(<RecurringCostsSettings canEdit />)
    await userEvent.click(await screen.findByRole('button', { name: /Add a subscription/ }))
    await userEvent.type(screen.getByLabelText(/What is paid for/), 'Thing')
    await userEvent.type(screen.getByLabelText(/Amount billed/), '0')
    await userEvent.click(screen.getByRole('button', { name: /Save subscription/ }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/above zero/)
    expect(mocked.create).not.toHaveBeenCalled()
  })

  it('changes a price as a new version, never an edit', async () => {
    mocked.supersede.mockResolvedValue(listing().costs[0])
    renderPanel(<RecurringCostsSettings canEdit />)

    await userEvent.click(await screen.findByRole('button', { name: /Change price/ }))
    const amount = screen.getByLabelText(/New amount/)
    await userEvent.clear(amount)
    await userEvent.type(amount, '120')
    await userEvent.click(screen.getByRole('button', { name: /Save new price/ }))

    await waitFor(() => expect(mocked.supersede).toHaveBeenCalled())
    const [costId, body] = mocked.supersede.mock.calls[0]
    expect(costId).toBe('cost-1')
    expect(body.amount).toBe('120')
    expect(body.effective_from).toMatch(/^\d{4}-\d{2}-\d{2}$/)
  })

  it('ends a subscription', async () => {
    mocked.end.mockResolvedValue(listing().costs[0])
    renderPanel(<RecurringCostsSettings canEdit />)
    await userEvent.click(await screen.findByRole('button', { name: /End today/ }))
    await waitFor(() => expect(mocked.end).toHaveBeenCalledWith('cost-1', expect.any(String)))
  })
})
