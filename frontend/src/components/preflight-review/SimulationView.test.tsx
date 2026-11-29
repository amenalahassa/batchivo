/** Simulation cards, results, FEA, the player's markers and notes (spec 013). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'

import { render, screen, within } from '@/test/test-utils'

import { SimulationView, type SimulationViewProps } from './SimulationView'
import { aVideo, anAnchor, anItem } from './reviewTestData'

const api = vi.hoisted(() => ({ videoFile: vi.fn() }))
vi.mock('@/lib/api/preflightReviews', () => ({ preflightReviewsApi: api }))

const marked = anItem({
  anchors: [
    anAnchor(),
    anAnchor({
      id: 'v',
      part_key: null,
      video_key: 'as_modelled.porter',
      time_s: 2.5,
    }),
  ],
})

beforeEach(() => {
  api.videoFile.mockReset().mockResolvedValue(new Blob(['x'], { type: 'video/mp4' }))
  vi.stubGlobal(
    'URL',
    Object.assign(URL, {
      createObjectURL: vi.fn(() => 'blob:v'),
      revokeObjectURL: vi.fn(),
    })
  )
})
afterEach(() => vi.unstubAllGlobals())

function setup(over: Partial<SimulationViewProps> = {}) {
  const props: SimulationViewProps = {
    reviewId: 'r1',
    videos: [
      aVideo(),
      aVideo({
        id: 'v2',
        key: 'fixed.lacher',
        scenario: 'lacher',
        variant: 'fixed',
        variant_label: 'corrigé',
        results: { payloads: { sac: { drift_mm: 80, lost: true } } },
      }),
    ],
    items: [marked],
    selectedItem: null,
    selectedVideoKey: 'as_modelled.porter',
    seek: null,
    canWrite: true,
    onSelectVideo: vi.fn(),
    onSelectItem: vi.fn(),
    onSeek: vi.fn(),
    onTimeChange: vi.fn(),
    onAddNote: vi.fn().mockResolvedValue({}),
    ...over,
  }
  render(<SimulationView {...props} />)
  return props
}

describe('SimulationView', () => {
  it('groups cards by variant and opens one', async () => {
    const props = setup({ selectedVideoKey: null })
    expect(screen.getByText(/Choisis un scénario/)).toBeInTheDocument()
    const fixed = screen.getByRole('region', { name: 'corrigé' })
    expect(within(fixed).getByText('Charge perdue')).toBeInTheDocument()
    await userEvent.click(within(fixed).getByRole('button', { name: /Lâcher/ }))
    expect(props.onSelectVideo).toHaveBeenCalledWith('fixed.lacher')
    expect(screen.getByRole('button', { name: /Porter/ })).toHaveTextContent('1 retour(s), 1 ouvert(s)')
  })

  it('shows the results, events and FEA of the open video', async () => {
    const props = setup()
    expect(screen.getByText('41,3 N')).toBeInTheDocument()
    expect(screen.getByText(/pivot_1 22,4 N · pivot_2 18 N · pivot_3 5,1 N/)).toBeInTheDocument()
    expect(screen.getByText(/dérive 3,2 mm · tenue/)).toBeInTheDocument()
    const fea = screen.getByRole('table', { name: 'Marges FEA' })
    expect(within(fea).getByText(/0,91/)).toHaveTextContent('⚠')
    await userEvent.click(screen.getByRole('button', { name: /0:01,2 · Pic poignée/ }))
    expect(props.onSeek).toHaveBeenCalledWith('as_modelled.porter', 1.2)
  })

  it('puts the items on the timeline; a marker seeks and selects', async () => {
    const props = setup()
    await screen.findByLabelText('Vidéo Porter')
    await userEvent.click(screen.getByRole('button', { name: /Repère C3 à 0:02,5/ }))
    expect(props.onSelectItem).toHaveBeenCalledWith(marked, 2.5)
    expect(props.onTimeChange).toHaveBeenCalledWith(2.5)
    expect(screen.getByText(/0:02,5 \/ 0:04,0/)).toBeInTheDocument()
  })

  it('adds a note at the current time', async () => {
    const props = setup()
    await userEvent.click(screen.getByRole('button', { name: /Événement Pic à 0:01,2/ }))
    await userEvent.type(screen.getByLabelText('Note à ce moment'), 'Le sac glisse')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter une note à 0:01,2' }))
    expect(props.onAddNote).toHaveBeenCalledWith('Le sac glisse', 'as_modelled.porter', 1.2)
    expect(screen.getByLabelText('Note à ce moment')).toHaveValue('')
  })

  it('hides the note box from a viewer and says when there is no video', () => {
    setup({ canWrite: false })
    expect(screen.queryByLabelText('Note à ce moment')).not.toBeInTheDocument()
  })

  it('explains how videos get published', () => {
    setup({ videos: [] })
    expect(screen.getByText('upload_preflight_review_video')).toBeInTheDocument()
  })

  it('says when the video cannot be loaded', async () => {
    api.videoFile.mockRejectedValue(new Error('x'))
    setup()
    expect(await screen.findByText('La vidéo n’a pas pu être chargée.')).toBeInTheDocument()
  })
})

describe('ReviewVideoPlayer markers', () => {
  it('stacks markers that share a moment so none hides another', async () => {
    const at = (id: string, number: number) =>
      anItem({
        id,
        number,
        anchors: [anAnchor({ id, part_key: null, video_key: 'as_modelled.porter', time_s: 2.5 })],
      })
    setup({ items: [at('a', 1), at('b', 2)] })
    const first = screen.getByRole('button', { name: /Repère C1 à 0:02,5/ })
    const second = screen.getByRole('button', { name: /Repère C2 à 0:02,5/ })
    expect(first.style.marginTop).toBe('0px')
    expect(second.style.marginTop).toBe('22px')
  })
})

describe('ReviewVideoPlayer files', () => {
  it('shows the poster when there is one, and offers the file when it cannot play', async () => {
    const poster = vi.fn().mockResolvedValue(new Blob(['p'], { type: 'image/png' }))
    Object.assign(api, { videoPoster: poster })
    setup({ videos: [aVideo({ has_poster: true })] })
    const video = await screen.findByLabelText('Vidéo Porter')
    expect(poster).toHaveBeenCalledWith('r1', 'as_modelled.porter')
    video.dispatchEvent(new Event('error'))
    expect(await screen.findByRole('link', { name: 'Télécharger le fichier' })).toHaveAttribute(
      'download',
      'porter.mp4'
    )
  })
})
