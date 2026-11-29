/** Picking an object of the library as a generation input (spec 016, US3). */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'

import { render, screen, waitFor } from '@/test/test-utils'

import { LibraryPicker } from './LibraryPicker'
import { aLibraryItem, anAsset } from './genaiTestData'

const api = vi.hoisted(() => ({
  listLibrary: vi.fn(),
  getBlob: vi.fn(() => new Promise(() => {})),
}))
vi.mock('@/lib/api/genai', () => ({ genaiApi: api }))

const phone = aLibraryItem({
  id: 'lib-phone',
  name: 'Phone',
  tags: ['object', 'phone'],
  asset: anAsset({ id: 'phone-photo' }),
  cutout: anAsset({ id: 'phone-cut' }),
})
const bag = aLibraryItem({
  id: 'lib-bag',
  name: 'Chalk bag',
  tags: ['climbing', 'object'],
  asset: anAsset({ id: 'bag-photo' }),
  cutout: null,
})

beforeEach(() => {
  api.listLibrary.mockReset()
  api.listLibrary.mockResolvedValue({ items: [phone, bag], total: 2 })
})

async function openPicker(onPick = vi.fn()) {
  render(<LibraryPicker onPick={onPick} />)
  await userEvent.click(screen.getByRole('button', { name: /Library/ }))
  await screen.findByText('Phone')
  return onPick
}

describe('LibraryPicker', () => {
  it('lists the objects with their tags', async () => {
    await openPicker()
    expect(screen.getByText('Chalk bag')).toBeInTheDocument()
    expect(screen.getByText('object · phone')).toBeInTheDocument()
    expect(api.listLibrary).toHaveBeenCalledWith({ q: undefined, tag: undefined, limit: 100 })
  })

  it('picks the cut-out or the photo', async () => {
    const onPick = await openPicker()
    await userEvent.click(screen.getByRole('button', { name: 'Use the cut-out of Phone' }))
    expect(onPick).toHaveBeenCalledWith({
      item: phone,
      asset: phone.cutout,
      label: 'Phone (cut-out)',
    })
    // the dialog closes after a pick
    await waitFor(() => expect(screen.queryByText('Chalk bag')).not.toBeInTheDocument())
  })

  it('offers the photo only when there is no cut-out', async () => {
    const onPick = await openPicker()
    expect(
      screen.queryByRole('button', { name: 'Use the cut-out of Chalk bag' })
    ).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Use the photo of Chalk bag' }))
    expect(onPick).toHaveBeenCalledWith({ item: bag, asset: bag.asset, label: 'Chalk bag' })
  })

  it('searches by words and filters by tag', async () => {
    await openPicker()
    await userEvent.type(screen.getByLabelText('Search the library'), 'chalk')
    await waitFor(() =>
      expect(api.listLibrary).toHaveBeenLastCalledWith({ q: 'chalk', tag: undefined, limit: 100 })
    )
    await userEvent.click(screen.getByRole('button', { name: 'climbing' }))
    await waitFor(() =>
      expect(api.listLibrary).toHaveBeenLastCalledWith({ q: 'chalk', tag: 'climbing', limit: 100 })
    )
  })

  it('says when the library is empty', async () => {
    api.listLibrary.mockResolvedValue({ items: [], total: 0 })
    render(<LibraryPicker onPick={vi.fn()} />)
    await userEvent.click(screen.getByRole('button', { name: /Library/ }))
    expect(await screen.findByText(/The library is empty/)).toBeInTheDocument()
  })
})
