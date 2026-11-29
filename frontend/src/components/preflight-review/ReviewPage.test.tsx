/** One review: tabs, selection across views, reply and decide (spec 012). */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'

import { render, screen, within } from '@/test/test-utils'
import type { ReviewItem } from '@/types/preflightReview'

import { ReviewPage } from './ReviewPage'
import { ReviewsList } from './ReviewsList'
import { aReview, aVideo, anAnchor, anItem } from './reviewTestData'

const roles = vi.hoisted(() => ({ canWrite: true, canCreateProduct: false }))
vi.mock('@/components/ideas/useIdeaRoles', () => ({
  useIdeaRoles: () => roles,
}))

// The canvases need WebGL: stand-ins report what they were given.
vi.mock('@/components/viewer/ReviewAssemblyView', () => ({
  default: ({ parts, selectedItem }: { parts: { key: string }[]; selectedItem: ReviewItem | null }) => (
    <div data-testid="assembly">
      {parts.map((p) => p.key).join(',')}|{selectedItem?.number ?? ''}
    </div>
  ),
}))
vi.mock('@/components/viewer/ReviewPlateView', () => ({
  default: ({ plate }: { plate: { key: string } }) => <div data-testid="slice">{plate.key}</div>,
}))

const api = vi.hoisted(() => ({
  list: vi.fn(),
  get: vi.fn(),
  reply: vi.fn(),
  decide: vi.fn(),
  addNote: vi.fn(),
  videoFile: vi.fn(),
  plateImage: vi.fn(() => new Promise(() => {})),
}))
vi.mock('@/lib/api/preflightReviews', () => ({ preflightReviewsApi: api }))

beforeEach(() => {
  roles.canWrite = true
  api.get.mockReset().mockResolvedValue(aReview())
  api.list.mockReset().mockResolvedValue({ items: [aReview()], total: 1 })
  api.reply.mockReset().mockResolvedValue({})
  api.decide.mockReset().mockResolvedValue({})
  api.addNote.mockReset().mockResolvedValue({ id: 'n1' })
  api.videoFile.mockReset().mockResolvedValue(new Blob(['x'], { type: 'video/mp4' }))
  URL.createObjectURL = vi.fn(() => 'blob:v')
  URL.revokeObjectURL = vi.fn()
})

describe('ReviewPage', () => {
  it('shows the review, its counts and the assembly parts', async () => {
    render(<ReviewPage reviewId="r1" />)
    expect(await screen.findByRole('heading', { name: 'Porte-sac v3' })).toBeInTheDocument()
    expect(screen.getByText('Trois points à revoir.')).toBeInTheDocument()
    expect(await screen.findByTestId('assembly')).toHaveTextContent('unit_00|')
  })

  it('opens the standalone part when a suggestion sits only there', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('button', { name: /Ajouter un second longeron/ }))
    expect(screen.getByTestId('assembly')).toHaveTextContent('joint_pair|7')
  })

  it('narrows the list to a part', async () => {
    render(<ReviewPage reviewId="r1" />)
    const units = await screen.findByRole('list', {
      name: 'Unités d’impression',
    })
    await userEvent.click(within(units).getByRole('button', { name: /Cadre/ }))
    expect(screen.getByText(/Sur : Cadre/)).toBeInTheDocument()
    expect(screen.queryByRole('article', { name: 'Suggestion S7' })).not.toBeInTheDocument()
  })

  it('replies and decides through the API', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('button', { name: /Plateau en porte-à-faux/ }))
    await userEvent.type(screen.getByLabelText('Ta réponse'), 'Vu')
    await userEvent.click(screen.getByRole('button', { name: 'Répondre' }))
    expect(api.reply).toHaveBeenCalledWith('r1', 'i1', 'Vu', undefined)
    await userEvent.click(screen.getByRole('button', { name: /Valider/ }))
    expect(api.decide).toHaveBeenCalledWith('r1', 'i1', {
      status: 'accepted',
      reason: undefined,
    })
  })

  it('opens the plate of the selected item in the slicing tab', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Tranchage' }))
    expect(screen.getByText(/Choisis une plaque/)).toBeInTheDocument()
    expect(screen.getByText(/3 h 13 min · 97,4 g/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Plateau en porte-à-faux/ }))
    expect(await screen.findByTestId('slice')).toHaveTextContent('2_cadre_sans#1')
  })

  it('shows the report', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Rapport' }))
    expect(screen.getByText(/Tout va bien sauf C3/)).toBeInTheDocument()
  })

  it('says when the review does not exist', async () => {
    api.get.mockRejectedValue({
      isAxiosError: true,
      response: { status: 404 },
    })
    render(<ReviewPage reviewId="nope" />)
    expect(
      await screen.findByRole('heading', {
        name: /introuvable|pas pu être chargée/,
      })
    ).toBeInTheDocument()
  })
})

describe('ReviewPage, simulation (spec 013)', () => {
  const simReview = () =>
    aReview({
      sim_report_md: '# Simulation\nlâcher : charge perdue',
      videos: [
        aVideo(),
        aVideo({
          id: 'v2',
          key: 'fixed.plier',
          scenario: 'plier',
          variant: 'fixed',
          variant_label: 'corrigé',
        }),
      ],
      items: [
        ...aReview().items,
        anItem({
          id: 'i9',
          number: 11,
          title: 'Pic poignée au lâcher',
          severity: 'medium',
          anchors: [
            anAnchor({ id: 'x' }),
            anAnchor({
              id: 'y',
              part_key: null,
              video_key: 'as_modelled.porter',
              time_s: 2.5,
            }),
          ],
        }),
      ],
    })

  beforeEach(() => api.get.mockResolvedValue(simReview()))

  it('selecting an item on a video opens it, and replies are pinned at its time', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Simulation' }))
    expect(screen.getByText(/Choisis un scénario/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Pic poignée au lâcher/ }))
    expect(await screen.findByLabelText('Vidéo Porter')).toBeInTheDocument()
    expect(screen.getByText(/Sur : Porter · tel que modélisé/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Repère C11 à 0:02,5/ })).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Ta réponse'), 'Vu à 2,5 s')
    await userEvent.click(screen.getByRole('button', { name: 'Répondre' }))
    expect(api.reply).toHaveBeenCalledWith('r1', 'i9', 'Vu à 2,5 s', {
      video_key: 'as_modelled.porter',
      time_s: 2.5,
    })
  })

  it('adds a note at the current time of the open video', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Simulation' }))
    await userEvent.click(screen.getByRole('button', { name: /Plier/ }))
    await userEvent.type(await screen.findByLabelText('Note à ce moment'), 'Le pli coince')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter une note à 0:00,0' }))
    expect(api.addNote).toHaveBeenCalledWith('r1', 'Le pli coince', { video_key: 'fixed.plier', time_s: 0 }, undefined)
  })

  it('shows the simulation report under the analysis report', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Rapport' }))
    expect(screen.getByRole('region', { name: 'Rapport de simulation' })).toHaveTextContent('charge perdue')
  })
})

describe('ReviewsList', () => {
  it('lists reviews with their counts', async () => {
    render(<ReviewsList ideaId="idea-1" />)
    expect(await screen.findByText('Porte-sac v3')).toBeInTheDocument()
    expect(screen.getByText(/2 ouvert\(s\) · 0 validé\(s\)/)).toBeInTheDocument()
    expect(api.list).toHaveBeenCalledWith({
      idea_id: 'idea-1',
      model_id: undefined,
    })
  })

  it('explains how a review gets published when there is none', async () => {
    api.list.mockResolvedValue({ items: [], total: 0 })
    render(<ReviewsList />)
    expect(await screen.findByText('publish_preflight_review')).toBeInTheDocument()
  })
})
