/** Saving a result to the object library (spec 016, FR-012). */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { AxiosError, AxiosHeaders } from 'axios'

import { render, screen } from '@/test/test-utils'

import { SaveToLibrary } from './SaveToLibrary'
import { aLibraryItem } from './genaiTestData'

const api = vi.hoisted(() => ({ addToLibrary: vi.fn() }))
vi.mock('@/lib/api/genai', () => ({ genaiApi: api }))
const roles = vi.hoisted(() => ({ canGenerate: true, canManageSettings: false }))
vi.mock('./useGenAIRoles', () => ({ useGenAIRoles: () => roles }))

beforeEach(() => {
  api.addToLibrary.mockReset()
  roles.canGenerate = true
})

describe('SaveToLibrary', () => {
  it('saves the result with a name and tags', async () => {
    api.addToLibrary.mockResolvedValue(aLibraryItem())
    render(<SaveToLibrary assetId="asset-9" />)
    await userEvent.click(screen.getByRole('button', { name: 'Save to library' }))
    const save = screen.getByRole('button', { name: 'Save' })
    expect(save).toBeDisabled() // no name yet
    await userEvent.type(screen.getByLabelText('Object name'), ' Phone ')
    await userEvent.type(screen.getByLabelText('Object tags'), 'object, Phone ,,')
    await userEvent.click(save)
    expect(api.addToLibrary).toHaveBeenCalledWith({
      asset_id: 'asset-9',
      name: 'Phone',
      tags: ['object', 'Phone'],
    })
    expect(await screen.findByText('Saved to the library.')).toBeInTheDocument()
  })

  it('shows the refusal as the server words it', async () => {
    const headers = new AxiosHeaders()
    api.addToLibrary.mockRejectedValue(
      new AxiosError('refused', '409', undefined, undefined, {
        status: 409,
        statusText: '',
        headers,
        config: { headers },
        data: { detail: { code: 'already_in_library', message: 'Already in the library' } },
      })
    )
    render(<SaveToLibrary assetId="asset-9" defaultName="Phone" />)
    await userEvent.click(screen.getByRole('button', { name: 'Save to library' }))
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText('Already in the library')).toBeInTheDocument()
  })

  it('is hidden from viewers', () => {
    roles.canGenerate = false
    render(<SaveToLibrary assetId="asset-9" />)
    expect(screen.queryByRole('button', { name: 'Save to library' })).not.toBeInTheDocument()
  })
})
