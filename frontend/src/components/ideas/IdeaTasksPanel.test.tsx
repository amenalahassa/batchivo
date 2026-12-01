/** The "Tâches" panel: list, tick, add, edit, drop, delete (spec 017, US1, US2). */
import { beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'

import { render, screen, waitFor, within } from '@/test/test-utils'
import type { IdeaTask } from '@/types/idea'

import { IdeaTasksPanel, SourceIdeaTasks } from './IdeaTasksPanel'

const api = vi.hoisted(() => ({
  listTasks: vi.fn(),
  createTask: vi.fn(),
  updateTask: vi.fn(),
  deleteTask: vi.fn(),
}))
vi.mock('@/lib/api/ideas', () => ({ ideasApi: api }))

function aTask(overrides: Partial<IdeaTask> = {}): IdeaTask {
  return {
    id: 'task-1',
    idea_id: 'idea-1',
    title: 'Rendus de vente',
    body: null,
    status: 'open',
    step: 'render',
    review_item_id: null,
    source_entry_id: null,
    created_by: null,
    created_at: '2026-11-29T10:00:00Z',
    updated_at: '2026-11-29T10:00:00Z',
    closed_at: null,
    ...overrides,
  }
}

const OPEN = aTask()
const DONE = aTask({
  id: 'task-2',
  title: 'Notice',
  step: 'ship',
  status: 'done',
  closed_at: '2026-11-30T09:00:00Z',
})

beforeEach(() => {
  Object.values(api).forEach((fn) => fn.mockReset())
  api.listTasks.mockImplementation(async (_ideaId: string, params: { status?: string }) =>
    params?.status === 'unfinished'
      ? { items: [OPEN], open_count: 1, total: 2 }
      : { items: [OPEN, DONE], open_count: 1, total: 2 },
  )
  api.updateTask.mockResolvedValue({})
  api.createTask.mockResolvedValue({})
  api.deleteTask.mockResolvedValue(undefined)
})

describe('IdeaTasksPanel', () => {
  it('shows unfinished tasks by default with the open count and step', async () => {
    render(<IdeaTasksPanel ideaId="idea-1" canWrite />)
    expect(await screen.findByText('Rendus de vente')).toBeInTheDocument()
    expect(screen.getByText('1 tâche ouverte')).toBeInTheDocument()
    expect(within(screen.getByTestId('task-task-1')).getByText('render')).toBeInTheDocument()
    expect(screen.queryByText('Notice')).not.toBeInTheDocument()
    expect(api.listTasks).toHaveBeenCalledWith('idea-1', { status: 'unfinished' })
  })

  it('"Toutes" shows closed tasks with their close date', async () => {
    render(<IdeaTasksPanel ideaId="idea-1" canWrite />)
    await screen.findByText('Rendus de vente')
    await userEvent.click(screen.getByRole('button', { name: 'Toutes (2)' }))
    const done = await screen.findByTestId('task-task-2')
    expect(within(done).getByText('Notice')).toHaveClass('line-through')
    expect(within(done).getByText(/Faite le/)).toBeInTheDocument()
    expect(api.listTasks).toHaveBeenLastCalledWith('idea-1', {})
  })

  it('ticking marks the task done; unticking re-opens it', async () => {
    render(<IdeaTasksPanel ideaId="idea-1" canWrite />)
    await userEvent.click(
      await screen.findByRole('checkbox', { name: 'Marquer « Rendus de vente » comme faite' }),
    )
    await waitFor(() =>
      expect(api.updateTask).toHaveBeenCalledWith('idea-1', 'task-1', { status: 'done' }),
    )

    await userEvent.click(screen.getByRole('button', { name: 'Toutes (2)' }))
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Rouvrir « Notice »' }))
    await waitFor(() =>
      expect(api.updateTask).toHaveBeenLastCalledWith('idea-1', 'task-2', { status: 'open' }),
    )
  })

  it('adds a task with its step, and refuses an empty title', async () => {
    render(<IdeaTasksPanel ideaId="idea-1" canWrite />)
    await screen.findByText('Rendus de vente')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    expect(screen.getByText('Le titre est obligatoire.')).toBeInTheDocument()
    expect(api.createTask).not.toHaveBeenCalled()

    await userEvent.type(screen.getByLabelText('Nouvelle tâche'), 'Tester la latte au choc')
    await userEvent.selectOptions(screen.getByLabelText('Étape de la nouvelle tâche'), 'test')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    await waitFor(() =>
      expect(api.createTask).toHaveBeenCalledWith('idea-1', {
        title: 'Tester la latte au choc',
        step: 'test',
      }),
    )
    await waitFor(() => expect(screen.getByLabelText('Nouvelle tâche')).toHaveValue(''))
  })

  it('shows the server refusal when adding fails', async () => {
    api.createTask.mockRejectedValue(new Error('Review item does not belong to this idea'))
    render(<IdeaTasksPanel ideaId="idea-1" canWrite />)
    await userEvent.type(await screen.findByLabelText('Nouvelle tâche'), 'x')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    expect(await screen.findByText('Review item does not belong to this idea')).toBeInTheDocument()
  })

  it('drops a task from the status menu and deletes another', async () => {
    render(<IdeaTasksPanel ideaId="idea-1" canWrite />)
    await userEvent.selectOptions(
      await screen.findByLabelText('Statut de « Rendus de vente »'),
      'dropped',
    )
    await waitFor(() =>
      expect(api.updateTask).toHaveBeenCalledWith('idea-1', 'task-1', { status: 'dropped' }),
    )
    await userEvent.click(screen.getByRole('button', { name: 'Supprimer « Rendus de vente »' }))
    await waitFor(() => expect(api.deleteTask).toHaveBeenCalledWith('idea-1', 'task-1'))
  })

  it('edits title, body and step inline', async () => {
    render(<IdeaTasksPanel ideaId="idea-1" canWrite />)
    await userEvent.click(
      await screen.findByRole('button', { name: 'Modifier « Rendus de vente »' }),
    )
    const title = screen.getByLabelText('Titre de la tâche')
    await userEvent.clear(title)
    await userEvent.type(title, 'Rendus PETG')
    await userEvent.type(screen.getByLabelText('Détails de la tâche'), 'noir et gris')
    await userEvent.selectOptions(screen.getByLabelText('Étape de la tâche'), '')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() =>
      expect(api.updateTask).toHaveBeenCalledWith('idea-1', 'task-1', {
        title: 'Rendus PETG',
        body: 'noir et gris',
        step: null,
      }),
    )
  })

  it('is read-only for a viewer', async () => {
    render(<IdeaTasksPanel ideaId="idea-1" canWrite={false} />)
    const box = await screen.findByRole('checkbox', {
      name: 'Marquer « Rendus de vente » comme faite',
    })
    expect(box).toBeDisabled()
    expect(screen.queryByLabelText('Nouvelle tâche')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Statut de « Rendus de vente »')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Supprimer/ })).not.toBeInTheDocument()
  })

  it('says when nothing is left to do', async () => {
    api.listTasks.mockResolvedValue({ items: [], open_count: 0, total: 1 })
    render(<IdeaTasksPanel ideaId="idea-1" canWrite />)
    expect(await screen.findByText('Aucune tâche ouverte.')).toBeInTheDocument()
    expect(screen.getByText('0 tâches ouvertes')).toBeInTheDocument()
  })
})

describe('SourceIdeaTasks (model page)', () => {
  it("shows the source idea's tasks", async () => {
    render(<SourceIdeaTasks ideaId="idea-1" ideaTitle="Support chaussures" canWrite />)
    expect(await screen.findByText('Rendus de vente')).toBeInTheDocument()
    expect(screen.getByText('Tâches de l’idée « Support chaussures »')).toBeInTheDocument()
    expect(api.listTasks).toHaveBeenCalledWith('idea-1', { status: 'unfinished' })
  })

  it('renders nothing for a model not made from an idea', () => {
    const { container } = render(<SourceIdeaTasks ideaId={null} canWrite />)
    expect(container).toBeEmptyDOMElement()
    expect(api.listTasks).not.toHaveBeenCalled()
  })
})
