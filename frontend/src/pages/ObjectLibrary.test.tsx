/** The object library page: browse, edit and delete library objects (spec 016). */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'

import { render, screen, waitFor, within } from '@/test/test-utils'
import { aLibraryItem, anAsset } from '@/components/genai/genaiTestData'

import { ObjectLibraryView } from './ObjectLibrary'

const api = vi.hoisted(() => ({
  listLibrary: vi.fn(),
  updateLibraryItem: vi.fn(),
  removeLibraryItem: vi.fn(),
  getBlob: vi.fn(() => new Promise(() => {})),
}))
vi.mock('@/lib/api/genai', () => ({ genaiApi: api }))
const roles = vi.hoisted(() => ({ canGenerate: true, canManageSettings: false }))
vi.mock('@/components/genai/useGenAIRoles', () => ({ useGenAIRoles: () => roles }))

const phone = aLibraryItem({
  id: 'lib-phone',
  name: 'Phone',
  description: 'black smartphone',
  tags: ['object', 'phone'],
  asset: anAsset({ id: 'phone-photo' }),
  cutout: anAsset({ id: 'phone-cut' }),
})
const bag = aLibraryItem({
  id: 'lib-bag',
  name: 'Chalk bag',
  description: null,
  tags: ['climbing', 'object'],
  asset: anAsset({ id: 'bag-photo' }),
  cutout: null,
  ai_generated: false,
})

beforeEach(() => {
  vi.clearAllMocks()
  roles.canGenerate = true
  api.listLibrary.mockResolvedValue({ items: [phone, bag], total: 2 })
  api.updateLibraryItem.mockResolvedValue(phone)
  api.removeLibraryItem.mockResolvedValue(undefined)
})

async function renderPage() {
  render(<ObjectLibraryView />)
  await screen.findByText('Phone')
}

describe('ObjectLibraryView', () => {
  it('lists objects with photo, cut-out, description and tags', async () => {
    await renderPage()
    expect(screen.getByRole('heading', { name: 'Object library' })).toBeInTheDocument()
    expect(screen.getByText('Chalk bag')).toBeInTheDocument()
    expect(screen.getByText('black smartphone')).toBeInTheDocument()
    expect(screen.getByText('object · phone')).toBeInTheDocument()
    expect(screen.getByText('No cut-out')).toBeInTheDocument()
    expect(api.listLibrary).toHaveBeenCalledWith({
      q: undefined,
      tag: undefined,
      skip: 0,
      limit: 48,
    })
  })

  it('shows an empty state', async () => {
    api.listLibrary.mockResolvedValue({ items: [], total: 0 })
    render(<ObjectLibraryView />)
    expect(await screen.findByText(/The library is empty/)).toBeInTheDocument()
  })

  it('searches by words and filters by tag', async () => {
    await renderPage()
    await userEvent.type(screen.getByLabelText('Search the library'), 'chalk')
    await waitFor(() =>
      expect(api.listLibrary).toHaveBeenLastCalledWith({
        q: 'chalk',
        tag: undefined,
        skip: 0,
        limit: 48,
      })
    )
    await userEvent.click(screen.getByRole('button', { name: 'climbing' }))
    await waitFor(() =>
      expect(api.listLibrary).toHaveBeenLastCalledWith({
        q: 'chalk',
        tag: 'climbing',
        skip: 0,
        limit: 48,
      })
    )
    expect(screen.getByRole('button', { name: 'climbing' })).toHaveAttribute(
      'aria-pressed',
      'true'
    )
  })

  it('pages through a large library', async () => {
    api.listLibrary.mockResolvedValue({ items: [phone, bag], total: 60 })
    await renderPage()
    expect(screen.getByText('1–48 of 60')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() =>
      expect(api.listLibrary).toHaveBeenLastCalledWith({
        q: undefined,
        tag: undefined,
        skip: 48,
        limit: 48,
      })
    )
  })

  it('edits the name, description and tags', async () => {
    await renderPage()
    await userEvent.click(screen.getByRole('button', { name: 'Edit Phone' }))
    const dialog = await screen.findByRole('dialog')
    const name = within(dialog).getByLabelText('Name')
    await userEvent.clear(name)
    await userEvent.type(name, 'Smartphone')
    await userEvent.clear(within(dialog).getByLabelText('Description'))
    const tags = within(dialog).getByLabelText('Tags (comma-separated)')
    await userEvent.clear(tags)
    await userEvent.type(tags, 'object, Gadget ,,')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))

    await waitFor(() =>
      expect(api.updateLibraryItem).toHaveBeenCalledWith('lib-phone', {
        name: 'Smartphone',
        description: null,
        tags: ['object', 'Gadget'],
      })
    )
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('can remove the cut-out', async () => {
    await renderPage()
    await userEvent.click(screen.getByRole('button', { name: 'Edit Phone' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(within(dialog).getByLabelText('Remove the cut-out'))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(api.updateLibraryItem).toHaveBeenCalledWith(
        'lib-phone',
        expect.objectContaining({ cutout_asset_id: null })
      )
    )
  })

  it('blocks a blank name', async () => {
    await renderPage()
    await userEvent.click(screen.getByRole('button', { name: 'Edit Chalk bag' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).queryByLabelText('Remove the cut-out')).not.toBeInTheDocument()
    await userEvent.clear(within(dialog).getByLabelText('Name'))
    expect(within(dialog).getByRole('button', { name: 'Save' })).toBeDisabled()
  })

  it('shows a refused edit', async () => {
    api.updateLibraryItem.mockRejectedValue({
      isAxiosError: true,
      response: { data: { detail: { code: 'input_invalid', message: 'Tag too long.' } } },
    })
    await renderPage()
    await userEvent.click(screen.getByRole('button', { name: 'Edit Phone' }))
    const dialog = await screen.findByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(await within(dialog).findByText('Tag too long.')).toBeInTheDocument()
  })

  it('deletes after confirmation', async () => {
    await renderPage()
    await userEvent.click(screen.getByRole('button', { name: 'Delete Chalk bag' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(within(dialog).getByText('Delete Chalk bag from the library?')).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete' }))
    await waitFor(() => expect(api.removeLibraryItem).toHaveBeenCalledWith('lib-bag'))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument())
  })

  it('cancelling a delete keeps the object', async () => {
    await renderPage()
    await userEvent.click(screen.getByRole('button', { name: 'Delete Phone' }))
    const dialog = await screen.findByRole('alertdialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(api.removeLibraryItem).not.toHaveBeenCalled()
  })

  it('viewers browse without edit or delete', async () => {
    roles.canGenerate = false
    await renderPage()
    expect(screen.queryByRole('button', { name: 'Edit Phone' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Delete Phone' })).not.toBeInTheDocument()
  })
})
