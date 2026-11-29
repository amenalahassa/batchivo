/** One review item: details, thread, reply and decisions (spec 012, US1–US2). */
import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { ItemCard, type ItemCardProps } from './ItemCard'
import { anEvent, anItem } from './reviewTestData'

function setup(over: Partial<ItemCardProps> = {}) {
  const props: ItemCardProps = {
    item: anItem(),
    selected: true,
    canWrite: true,
    placeLabel: () => 'Cadre',
    onSelect: vi.fn(),
    onReply: vi.fn().mockResolvedValue({}),
    onDecide: vi.fn().mockResolvedValue({}),
    ...over,
  }
  render(<ItemCard {...props} />)
  return props
}

describe('ItemCard', () => {
  it('shows a collapsed item and selects it on click', async () => {
    const props = setup({ selected: false })
    expect(screen.getByRole('article', { name: 'Constat C3' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Ta réponse')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Plateau en porte-à-faux/ }))
    expect(props.onSelect).toHaveBeenCalledWith(props.item)
  })

  it('shows rule, measured value, place and thread when selected', () => {
    setup({
      item: anItem({
        events: [
          anEvent(),
          anEvent({
            id: 'e2',
            source: 'agent',
            author: { id: 'a', name: 'Agent' },
          }),
        ],
      }),
    })
    expect(screen.getByText('cantilever.max_ratio')).toBeInTheDocument()
    expect(screen.getByText('4,2 : 1')).toBeInTheDocument()
    expect(screen.getAllByText('Je fixe le plateau.')).toHaveLength(2)
    expect(screen.getByText('agent')).toBeInTheDocument()
  })

  it('sends a trimmed reply and clears the box', async () => {
    const props = setup()
    const box = screen.getByLabelText('Ta réponse')
    expect(screen.getByRole('button', { name: 'Répondre' })).toBeDisabled()
    await userEvent.type(box, '  Ok  ')
    await userEvent.click(screen.getByRole('button', { name: 'Répondre' }))
    expect(props.onReply).toHaveBeenCalledWith(props.item, 'Ok', undefined)
    expect(box).toHaveValue('')
  })

  it('accepts, and rejects with a reason', async () => {
    const props = setup()
    await userEvent.click(screen.getByRole('button', { name: /Valider/ }))
    expect(props.onDecide).toHaveBeenCalledWith(props.item, 'accepted')
    await userEvent.click(screen.getByRole('button', { name: /Rejeter/ }))
    await userEvent.type(screen.getByLabelText('Raison du rejet'), 'Déjà réparé')
    await userEvent.click(screen.getByRole('button', { name: 'Confirmer le rejet' }))
    expect(props.onDecide).toHaveBeenCalledWith(props.item, 'rejected', 'Déjà réparé')
  })

  it('reopens a decided item and shows who decided', async () => {
    const props = setup({
      item: anItem({
        status: 'accepted',
        status_at: '2026-11-28T05:26:50Z',
        status_by: { id: 'u', name: 'Konrad' },
      }),
    })
    expect(screen.queryByRole('button', { name: /Valider/ })).not.toBeInTheDocument()
    expect(screen.getByText(/Validé par Konrad/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Rouvrir/ }))
    expect(props.onDecide).toHaveBeenCalledWith(props.item, 'open')
  })

  it('shows an error when an action fails', async () => {
    setup({ onDecide: vi.fn().mockRejectedValue(new Error('x')) })
    await userEvent.click(screen.getByRole('button', { name: /Valider/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('L’action n’a pas abouti')
  })

  it('hides the actions from a viewer', () => {
    setup({ canWrite: false })
    expect(screen.queryByLabelText('Ta réponse')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Valider/ })).not.toBeInTheDocument()
  })

  it('pins a reply at the open video time, or not (spec 013)', async () => {
    const at = { video_key: 'as_modelled.porter', time_s: 3.14 }
    const props = setup({ videoMoment: at })
    await userEvent.type(screen.getByLabelText('Ta réponse'), 'Ici')
    await userEvent.click(screen.getByRole('button', { name: 'Répondre' }))
    expect(props.onReply).toHaveBeenLastCalledWith(props.item, 'Ici', at)
    await userEvent.click(screen.getByLabelText(/Épingler la réponse à 0:03,1/))
    await userEvent.type(screen.getByLabelText('Ta réponse'), 'Partout')
    await userEvent.click(screen.getByRole('button', { name: 'Répondre' }))
    expect(props.onReply).toHaveBeenLastCalledWith(props.item, 'Partout', undefined)
  })

  it('seeks to the time of a reply made on a video', async () => {
    const onSeek = vi.fn()
    setup({
      onSeek,
      item: anItem({ events: [anEvent({ video_key: 'v', time_s: 2 })] }),
    })
    await userEvent.click(screen.getByRole('button', { name: /à 0:02,0/ }))
    expect(onSeek).toHaveBeenCalledWith('v', 2)
  })

  it('links the codes in its body and thread, and cites the title codes (spec 014)', async () => {
    const onCode = vi.fn()
    const resolveCode = (code: string) =>
      code.startsWith('PSV3-P01') ? { code, title: 'PSV3-P01 · Cadre', partKeys: ['unit_00'] } : null
    setup({
      item: anItem({
        title: 'Col de PSV3-P01.2 trop fin',
        body: 'Voir PSV3-P01.2:col et PSV3-P77.',
        events: [anEvent({ body: 'Corrigé sur PSV3-P01' })],
      }),
      resolveCode,
      onCode,
    })
    await userEvent.click(screen.getByRole('button', { name: 'Code PSV3-P01.2:col : PSV3-P01 · Cadre' }))
    expect(onCode).toHaveBeenCalledWith('PSV3-P01.2:col')
    expect(screen.getByText('PSV3-P77').tagName).toBe('CODE')
    await userEvent.click(screen.getByRole('button', { name: 'Code PSV3-P01 : PSV3-P01 · Cadre' }))
    expect(onCode).toHaveBeenLastCalledWith('PSV3-P01')
    expect(screen.getByText('Cite')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Code PSV3-P01.2 : PSV3-P01 · Cadre' })).toBeInTheDocument()
  })
})
