/** Operator comments and the model's vocabulary (spec 015): composer, sketches, vocabulary. */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { fireEvent } from '@testing-library/react'

import { render, screen, waitFor, within } from '@/test/test-utils'

import { ModelVocabulary, ModelVocabularySection } from './ModelVocabulary'
import { NoteComposer } from './NoteComposer'
import { SketchView } from './SketchView'
import { aPart, aReview, aSketch, anAnchor, anItem } from './reviewTestData'

vi.mock('@/components/ideas/AuthImage', () => ({
  AuthImage: ({ alt }: { alt: string }) => <span role="img" aria-label={alt} />,
}))

const api = vi.hoisted(() => ({ vocabulary: vi.fn() }))
vi.mock('@/lib/api/preflightReviews', () => ({ preflightReviewsApi: api }))

const VOCAB = {
  model_code: 'PSV3',
  model_name: 'Porte-sac d’escalade v3',
  submodels: [{ code: 'PSV3-S2', name: 'Étage du haut' }],
  pieces: [
    {
      code: 'PSV3-P03',
      name: 'Bras du haut avec axe et bague (avant gauche)',
      label: 'Bras',
      submodel_code: 'PSV3-S2',
      bodies: [{ code: 'PSV3-P03.2', name: 'axe' }],
    },
    { code: 'PSV3-T01', name: 'Articulation axe + bague', label: 'Essai', submodel_code: null, bodies: [] },
  ],
}

describe('NoteComposer', () => {
  it('sends the text with the code normalized, then clears the text', async () => {
    const onSubmit = vi.fn().mockResolvedValue({})
    const onCodeChange = vi.fn()
    render(
      <NoteComposer
        target="toute la revue"
        codes={[{ code: 'PSV3-P03', name: 'Bras' }]}
        code="psv3-p03.2:Col"
        onCodeChange={onCodeChange}
        onSubmit={onSubmit}
        onCancel={vi.fn()}
      />
    )
    expect(screen.getByText('toute la revue')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Ton commentaire'), ' trop fin ')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(onSubmit).toHaveBeenCalledWith('trop fin', 'PSV3-P03.2:col')
    expect(screen.getByLabelText('Ton commentaire')).toHaveValue('')
  })

  it('says why the server refused, and hides the code field without codes', async () => {
    const onSubmit = vi.fn().mockRejectedValue({
      isAxiosError: true,
      response: { status: 422, data: { detail: 'note: code PSV3-P99 is not in this review' } },
    })
    render(
      <NoteComposer target="x" codes={[]} code="" onCodeChange={vi.fn()} onSubmit={onSubmit} onCancel={vi.fn()} />
    )
    expect(screen.queryByLabelText('Code de la pièce')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Envoyer' })).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Ton commentaire'), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('PSV3-P99 is not in this review')
  })
})

describe('SketchView', () => {
  const props = () => ({
    items: [] as ReturnType<typeof anItem>[],
    selectedItem: null,
    selectedSketchId: null,
    canWrite: true,
    onSelectSketch: vi.fn(),
    onSelectItem: vi.fn(),
    onAddNote: vi.fn().mockResolvedValue({}),
  })

  it('explains when there is no idea or no sketch', () => {
    const { rerender } = render(<SketchView {...props()} review={aReview({ idea_id: null })} />)
    expect(screen.getByText(/liée à aucune idée/)).toBeInTheDocument()
    rerender(<SketchView {...props()} review={aReview({ idea_id: 'idea1', sketches: [] })} />)
    expect(screen.getByText(/pas encore de croquis/)).toBeInTheDocument()
  })

  it('shows the pins on the open sketch and selects their item', async () => {
    const note = anItem({
      id: 'n1',
      kind: 'note',
      number: 2,
      title: 'Agrandir le crochet',
      severity: null,
      anchors: [anAnchor({ part_key: null, sketch_entry_id: 'sk1', position: [0.5, 0.25] as never })],
    })
    const p = { ...props(), items: [note] }
    render(<SketchView {...p} review={aReview({ idea_id: 'idea1', sketches: [aSketch()] })} />)
    const pin = screen.getByRole('button', { name: 'Épingle N2 : Agrandir le crochet' })
    expect(pin).toHaveStyle({ left: '50%', top: '25%' })
    await userEvent.click(pin)
    expect(p.onSelectItem).toHaveBeenCalledWith(note)
  })

  it('places a comment where the sketch is clicked, with a code', async () => {
    const p = props()
    const review = aReview({
      idea_id: 'idea1',
      sketches: [aSketch(), aSketch({ id: 'sk2', label: 'dessus.png', iteration: 1 })],
      parts: [aPart({ code: 'PSV3-P03' })],
    })
    render(<SketchView {...p} review={review} selectedSketchId="sk2" />)
    await userEvent.click(screen.getByRole('button', { name: 'Commenter ce croquis' }))
    const surface = screen.getByTestId('sketch-surface')
    surface.getBoundingClientRect = () => ({ left: 100, top: 50, width: 200, height: 100 }) as DOMRect
    fireEvent.click(surface, { clientX: 150, clientY: 125 })
    expect(screen.getByText(/dessus\.png, au point \(25 %, 75 %\)/)).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Code de la pièce'), 'psv3-p03')
    await userEvent.type(screen.getByLabelText('Ton commentaire'), 'Plus large')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(p.onAddNote).toHaveBeenCalledWith('Plus large', [
      { sketch_entry_id: 'sk2', position: [0.25, 0.75], code: 'PSV3-P03' },
    ])
  })

  it('a viewer cannot comment', () => {
    render(<SketchView {...props()} canWrite={false} review={aReview({ idea_id: 'i', sketches: [aSketch()] })} />)
    expect(screen.queryByRole('button', { name: 'Commenter ce croquis' })).not.toBeInTheDocument()
  })
})

describe('ModelVocabulary', () => {
  it('explains each level with this model’s own example', async () => {
    const onCode = vi.fn()
    render(<ModelVocabulary vocabulary={VOCAB} onCode={onCode} />)
    const levels = screen.getByRole('table', { name: 'Niveaux de code' })
    const row = (name: string) => within(levels).getByText(name).closest('tr') as HTMLElement
    expect(row('Modèle')).toHaveTextContent('PSV3 = Porte-sac d’escalade v3')
    expect(row('Sous-modèle')).toHaveTextContent('PSV3-S2 = Étage du haut')
    expect(row('Pièce')).toHaveTextContent('PSV3-P03 = Bras du haut avec axe et bague (avant gauche)')
    expect(row('Corps')).toHaveTextContent('PSV3-P03.2 = axe, dans PSV3-P03')
    expect(row('Zone')).toHaveTextContent('PSV3-P03.2:col = le col de PSV3-P03.2 (axe)')
    expect(row('Éprouvette')).toHaveTextContent('PSV3-T01 = Articulation axe + bague')
    const list = screen.getByRole('region', { name: 'Codes du modèle' })
    expect(within(list).getByText('Hors sous-modèle')).toBeInTheDocument()
    await userEvent.click(within(levels).getByRole('button', { name: 'PSV3-P03.2:col' }))
    expect(onCode).toHaveBeenCalledWith('PSV3-P03.2:col')
  })

  it('says when a level has no example in this model', () => {
    render(<ModelVocabulary vocabulary={{ ...VOCAB, submodels: [], pieces: [VOCAB.pieces[0]] }} />)
    const levels = screen.getByRole('table', { name: 'Niveaux de code' })
    const row = within(levels).getByText('Éprouvette').closest('tr') as HTMLElement
    expect(row).toHaveTextContent('aucun dans ce modèle')
  })
})

describe('ModelVocabularySection', () => {
  beforeEach(() => {
    api.vocabulary.mockReset()
  })

  it('shows the vocabulary of the model’s coded review', async () => {
    api.vocabulary.mockResolvedValue({ ...VOCAB, model_id: 'm1', review_id: 'r1', review_title: 'Revue v3' })
    render(<ModelVocabularySection modelId="m1" />)
    expect(await screen.findByText('Vocabulaire')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Revue v3' })).toBeInTheDocument()
    expect(api.vocabulary).toHaveBeenCalledWith('m1')
  })

  it('shows nothing when the model has no coded review', async () => {
    api.vocabulary.mockRejectedValue({ isAxiosError: true, response: { status: 404 } })
    const { container } = render(<ModelVocabularySection modelId="m2" />)
    await waitFor(() => expect(api.vocabulary).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })
})
