/** Items grouped by kind with a status filter (spec 012, FR-014). */
import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ItemsPanel } from './ItemsPanel'
import { aReview, anItem } from './reviewTestData'

const items = [...aReview().items, anItem({ id: 'i3', number: 10, title: 'Pont trop long', status: 'rejected' })]

function setup(over: Partial<Parameters<typeof ItemsPanel>[0]> = {}) {
  const onSelect = vi.fn()
  render(
    <ItemsPanel
      items={items}
      allItems={items}
      selectedId={null}
      onSelect={onSelect}
      canWrite
      placeLabel={() => 'Cadre'}
      onReply={vi.fn()}
      onDecide={vi.fn()}
      {...over}
    />
  )
  return { onSelect }
}

describe('ItemsPanel', () => {
  it('groups items by kind with open counts', () => {
    setup()
    expect(screen.getByRole('heading', { name: /Constats · 1 ouvert sur 2/ })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: /Suggestions · 1 ouvert sur 1/ })).toBeInTheDocument()
  })

  it('filters by status', async () => {
    setup()
    await userEvent.click(screen.getByRole('button', { name: 'Rejeté (1)' }))
    expect(screen.getByRole('article', { name: 'Constat C10' })).toBeInTheDocument()
    expect(screen.queryByRole('article', { name: 'Constat C3' })).not.toBeInTheDocument()
    expect(screen.getByText('Aucun avec ce statut.')).toBeInTheDocument()
  })

  it('uses a shared status filter when given one', async () => {
    const onStatusChange = vi.fn()
    setup({ status: 'open', onStatusChange })
    expect(screen.queryByRole('article', { name: 'Constat C10' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Tous (3)' }))
    expect(onStatusChange).toHaveBeenCalledWith('all')
  })

  it('shows only the kinds asked for, and widens a narrowed list', async () => {
    const onClearScope = vi.fn()
    setup({ kinds: ['suggestion'], scopeLabel: 'Cadre', onClearScope })
    expect(screen.queryByRole('article', { name: 'Constat C3' })).not.toBeInTheDocument()
    expect(screen.getByText(/Répond à|Ajouter un second longeron/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'tout afficher' }))
    expect(onClearScope).toHaveBeenCalled()
  })

  it('selects, then unselects the chosen item', async () => {
    const { onSelect } = setup({ selectedId: 'i1' })
    await userEvent.click(screen.getByRole('button', { name: /Plateau en porte-à-faux/ }))
    expect(onSelect).toHaveBeenCalledWith(null)
  })
})
