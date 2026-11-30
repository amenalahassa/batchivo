/** One review: tabs, selection across views, reply and decide (spec 012). */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'

import { render, screen, within } from '@/test/test-utils'
import type { ReviewItem } from '@/types/preflightReview'

import { ReviewPage } from './ReviewPage'
import { ReviewsList } from './ReviewsList'
import { aPart, aPlate, aReview, aSketch, aSliceFile, aVideo, anAnchor, anItem } from './reviewTestData'

const roles = vi.hoisted(() => ({ canWrite: true, canCreateProduct: false }))
vi.mock('@/components/ideas/useIdeaRoles', () => ({
  useIdeaRoles: () => roles,
}))

// The canvases need WebGL: stand-ins report what they were given.
vi.mock('@/components/viewer/ReviewAssemblyView', () => ({
  default: ({
    parts,
    selectedItem,
    highlightKeys,
    onPickPoint,
  }: {
    parts: { key: string }[]
    selectedItem: ReviewItem | null
    highlightKeys?: string[]
    onPickPoint?: (key: string, position: number[], normal: number[]) => void
  }) => (
    <div data-testid="assembly">
      {parts.map((p) => p.key).join(',')}|{selectedItem?.number ?? ''}|{(highlightKeys ?? []).join(',')}
      {onPickPoint &&
        parts.map((p) => (
          <button key={p.key} type="button" onClick={() => onPickPoint(p.key, [1, 2, 3], [0, 0, 1])}>
            Point sur {p.key}
          </button>
        ))}
    </div>
  ),
}))
vi.mock('@/components/viewer/ReviewPlateView', () => ({
  default: ({
    plate,
    onPick,
    draftPoint,
  }: {
    plate: { key: string }
    onPick?: (pick: { position: number[]; layer: number; objectName: string | null }) => void
    draftPoint?: number[] | null
  }) => (
    <div data-testid="slice">
      {plate.key}
      {draftPoint && <span data-testid="draft-point">{draftPoint.join(',')}</span>}
      {onPick && (
        <>
          <button type="button" onClick={() => onPick({ position: [40, 41.5, 2.4], layer: 12, objectName: 'unit_00.stl' })}>
            Clic sur l’objet
          </button>
          <button type="button" onClick={() => onPick({ position: [200, 10, 0.2], layer: 1, objectName: null })}>
            Clic hors objet
          </button>
        </>
      )}
    </div>
  ),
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
vi.mock('@/components/ideas/AuthImage', () => ({
  AuthImage: ({ alt }: { alt: string }) => <span role="img" aria-label={alt} />,
}))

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
    expect(await screen.findByTestId('assembly')).toHaveTextContent('unit_00||')
    expect(screen.queryByTestId('carried-from')).not.toBeInTheDocument()
  })

  it('says which review it took over and shows that review’s model', async () => {
    api.get.mockResolvedValue(
      aReview({
        previous_review_id: 'r0',
        previous_review_title: 'Contrôle v2',
        parts: [aPart({ carried: true })],
        slice_files: [aSliceFile({ carried: true }), aSliceFile({ id: 's2', key: 'b', carried: false })],
      }),
    )
    render(<ReviewPage reviewId="r1" />)
    const line = await screen.findByTestId('carried-from')
    expect(line).toHaveTextContent('Reprend la revue Contrôle v2 · Repris sans changement : 1 pièce et 1 fichier tranché')
    expect(within(line).getByRole('link', { name: 'Contrôle v2' })).toHaveAttribute('href', '/preflight-reviews/$reviewId')
    expect(await screen.findByTestId('assembly')).toHaveTextContent('unit_00||')
  })

  it('opens the standalone part when a suggestion sits only there', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('button', { name: /Ajouter un second longeron/ }))
    expect(screen.getByTestId('assembly')).toHaveTextContent('joint_pair|7|')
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

  it('lays the plate list out below the slice viewer, not under a pinned viewer (bugcap #62)', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Tranchage' }))
    const viewer = screen.getByRole('region', { name: 'Visualiseur de tranchage' })
    const plate = screen.getByText(/3 h 13 min · 97,4 g/)
    // A sticky (or translucent, stacked) viewer let the list scroll up beneath it.
    expect(viewer.className).not.toMatch(/sticky|z-\d|\/\d0\b/)
    expect(viewer).not.toContainElement(plate)
    expect(viewer.compareDocumentPosition(plate) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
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
    expect(api.addNote).toHaveBeenCalledWith('r1', {
      body: 'Le pli coince',
      anchors: [{ video_key: 'fixed.plier', time_s: 0 }],
    })
  })

  it('shows the simulation report under the analysis report', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Rapport' }))
    expect(screen.getByRole('region', { name: 'Rapport de simulation' })).toHaveTextContent('charge perdue')
  })
})

describe('ReviewPage, codes (spec 014)', () => {
  const codedReview = () =>
    aReview({
      model_code: 'PSV3',
      model_name: 'Porte-sac v3',
      submodels: [{ code: 'PSV3-S1', name: 'Châssis' }],
      parts: [
        aPart({ code: 'PSV3-P01', name: 'Cadre', submodel_code: 'PSV3-S1' }),
        aPart({ id: 'p3', key: 'unit_01', label: 'Bras', code: 'PSV3-P02', submodel_code: 'PSV3-S1' }),
        aPart({ id: 'p2', key: 'joint_pair', label: 'Paire d’articulations', placement: 'standalone', code: 'PSV3-T01' }),
      ],
      items: [
        ...aReview().items,
        anItem({
          id: 'i5',
          number: 5,
          title: 'Bras trop souple',
          body: 'Renforcer PSV3-P02.',
          anchors: [],
        }),
      ],
    })

  beforeEach(() => api.get.mockResolvedValue(codedReview()))

  it('groups the parts by sub-model with their codes', async () => {
    render(<ReviewPage reviewId="r1" />)
    const chassis = await screen.findByRole('list', { name: 'Châssis' })
    expect(within(chassis).getByRole('button', { name: /PSV3-P01\s*Cadre/ })).toBeInTheDocument()
    expect(within(chassis).getByRole('button', { name: /PSV3-P02\s*Bras/ })).toBeInTheDocument()
    const toolbar = screen.getByRole('toolbar', { name: 'Pièces' })
    expect(within(toolbar).getByRole('button', { name: /PSV3-T01 · Paire/ })).toBeInTheDocument()
  })

  it('a code link highlights its part and narrows the list to the items citing it', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('button', { name: /Bras trop souple/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Code PSV3-P02 : PSV3-P02 · Bras' }))
    expect(screen.getByTestId('assembly')).toHaveTextContent('||unit_01')
    expect(screen.getByText(/Sur : PSV3-P02 · Bras/)).toBeInTheDocument()
    expect(screen.getByRole('article', { name: 'Constat C5' })).toBeInTheDocument()
    expect(screen.queryByRole('article', { name: 'Constat C3' })).not.toBeInTheDocument()
  })

  it('the code field opens the standalone coupon, and a sub-model lights all its parts', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.type(await screen.findByLabelText('Aller au code'), 'psv3-t01')
    await userEvent.click(screen.getByRole('button', { name: 'Afficher' }))
    expect(screen.getByTestId('assembly')).toHaveTextContent('joint_pair||joint_pair')
    expect(screen.getByRole('article', { name: 'Suggestion S7' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Assemblage' }))
    await userEvent.click(screen.getByRole('button', { name: 'PSV3-S1' }))
    expect(screen.getByTestId('assembly')).toHaveTextContent('unit_00,unit_01||unit_00,unit_01')
  })
})

describe('ReviewPage, comments and vocabulary (spec 015)', () => {
  const commented = () =>
    aReview({
      idea_id: 'idea1',
      model_code: 'PSV3',
      model_name: 'Porte-sac v3',
      submodels: [{ code: 'PSV3-S1', name: 'Châssis' }],
      parts: [
        aPart({ code: 'PSV3-P01', name: 'Cadre', submodel_code: 'PSV3-S1', bodies: [{ code: 'PSV3-P01.2', name: 'axe' }] }),
        aPart({ id: 'p2', key: 'joint_pair', label: 'Paire', placement: 'standalone', code: 'PSV3-T01' }),
      ],
      slice_files: [aSliceFile({ plates: [aPlate({ objects: [{ name: 'unit_00.stl', bbox: [0, 0, 1, 1] }] })] })],
      sketches: [aSketch()],
      items: [
        ...aReview().items,
        anItem({
          id: 'n4',
          kind: 'note',
          number: 4,
          title: 'Revoir tout le plateau',
          severity: null,
          anchors: [],
        }),
      ],
    })

  beforeEach(() => {
    api.get.mockResolvedValue(commented())
  })

  it('comments at a point of a piece, with its code filled in', async () => {
    render(<ReviewPage reviewId="r1" />)
    expect(await screen.findByRole('article', { name: 'Note N4' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Commenter' }))
    await userEvent.click(screen.getByRole('button', { name: 'Point sur unit_00' }))
    expect(screen.getByText('PSV3-P01 · Cadre, au point cliqué')).toBeInTheDocument()
    expect(screen.getByLabelText('Code de la pièce')).toHaveValue('PSV3-P01')
    await userEvent.clear(screen.getByLabelText('Code de la pièce'))
    await userEvent.type(screen.getByLabelText('Code de la pièce'), 'psv3-p01.2:col')
    await userEvent.type(screen.getByLabelText('Ton commentaire'), 'Trop fin ici')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(api.addNote).toHaveBeenCalledWith('r1', {
      body: 'Trop fin ici',
      anchors: [{ part_key: 'unit_00', position: [1, 2, 3], normal: [0, 0, 1], code: 'PSV3-P01.2:col' }],
    })
    expect(screen.queryByLabelText('Ton commentaire')).not.toBeInTheDocument()
  })

  it('comments on a code alone, or on the whole review', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('button', { name: 'Commenter' }))
    expect(screen.getByText('toute la revue')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Code de la pièce'), 'PSV3-S1')
    expect(screen.getByText('PSV3-S1 · Châssis')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Ton commentaire'), 'Tout le châssis')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(api.addNote).toHaveBeenLastCalledWith('r1', { body: 'Tout le châssis', anchors: [{ code: 'PSV3-S1' }] })
    await userEvent.click(screen.getByRole('button', { name: 'Commenter' }))
    await userEvent.type(screen.getByLabelText('Ton commentaire'), 'Global')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(api.addNote).toHaveBeenLastCalledWith('r1', { body: 'Global', anchors: [] })
  })

  it('comments on a plate, an object of it and a layer', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Tranchage' }))
    await userEvent.click(screen.getByRole('button', { name: /Plaque 1/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Commenter cette plaque' }))
    await userEvent.selectOptions(screen.getByLabelText('Objet de la plaque'), 'unit_00.stl')
    expect(screen.getByLabelText('Code de la pièce')).toHaveValue('PSV3-P01')
    await userEvent.type(screen.getByLabelText('Couche'), '40')
    await userEvent.type(screen.getByLabelText('Ton commentaire'), 'Pont trop long')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(api.addNote).toHaveBeenCalledWith('r1', {
      body: 'Pont trop long',
      anchors: [{ plate_key: '2_cadre_sans#1', object_name: 'unit_00.stl', layer: 40, code: 'PSV3-P01' }],
    })
  })

  it('pins a plate comment on the object clicked in the viewer, at its point and layer', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Tranchage' }))
    await userEvent.click(screen.getByRole('button', { name: /Plaque 1/ }))
    // Not commenting: a click on the plate picks nothing.
    expect(screen.queryByRole('button', { name: 'Clic sur l’objet' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Commenter cette plaque' }))
    await userEvent.click(screen.getByRole('button', { name: 'Clic sur l’objet' }))
    expect(screen.getByTestId('draft-point')).toHaveTextContent('40,41.5,2.4')
    expect(screen.getByLabelText('Objet de la plaque')).toHaveValue('unit_00.stl')
    expect(screen.getByLabelText('Code de la pièce')).toHaveValue('PSV3-P01')
    expect(screen.getByText(/objet unit_00\.stl · couche 12 · au point cliqué/)).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Ton commentaire'), 'Éprouvette décollée')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(api.addNote).toHaveBeenLastCalledWith('r1', {
      body: 'Éprouvette décollée',
      anchors: [
        {
          plate_key: '2_cadre_sans#1',
          object_name: 'unit_00.stl',
          position: [40, 41.5, 2.4],
          layer: 12,
          code: 'PSV3-P01',
        },
      ],
    })
  })

  it('pins a plate comment at a point off any object, and the point can be removed', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Tranchage' }))
    await userEvent.click(screen.getByRole('button', { name: /Plaque 1/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Commenter cette plaque' }))
    await userEvent.click(screen.getByRole('button', { name: 'Clic hors objet' }))
    expect(screen.getByLabelText('Objet de la plaque')).toHaveValue('')
    await userEvent.type(screen.getByLabelText('Ton commentaire'), 'Ligne de purge épaisse')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(api.addNote).toHaveBeenLastCalledWith('r1', {
      body: 'Ligne de purge épaisse',
      anchors: [{ plate_key: '2_cadre_sans#1', position: [200, 10, 0.2], layer: 1 }],
    })
    await userEvent.click(screen.getByRole('button', { name: 'Commenter cette plaque' }))
    await userEvent.click(screen.getByRole('button', { name: 'Clic hors objet' }))
    await userEvent.click(screen.getByRole('button', { name: 'Retirer le point' }))
    expect(screen.queryByTestId('draft-point')).not.toBeInTheDocument()
  })

  it('shows the sketches and the vocabulary, whose codes focus the model', async () => {
    render(<ReviewPage reviewId="r1" />)
    await userEvent.click(await screen.findByRole('tab', { name: 'Croquis' }))
    expect(screen.getByRole('img', { name: 'Croquis vue-de-face.png' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Commenter ce croquis' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('tab', { name: 'Vocabulaire' }))
    const levels = screen.getByRole('table', { name: 'Niveaux de code' })
    expect(within(levels).getByText('Pièce').closest('tr')).toHaveTextContent('PSV3-P01 = Cadre')
    await userEvent.click(within(levels).getByRole('button', { name: 'PSV3-P01.2' }))
    expect(screen.getByTestId('assembly')).toHaveTextContent('||unit_00')
  })

  it('a viewer reads but cannot comment', async () => {
    roles.canWrite = false
    render(<ReviewPage reviewId="r1" />)
    expect(await screen.findByRole('article', { name: 'Note N4' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Commenter' })).not.toBeInTheDocument()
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
