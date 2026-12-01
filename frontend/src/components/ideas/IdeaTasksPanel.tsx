/**
 * "Tâches": the task backlog of an idea (spec 017, US1, US2, US5).
 *
 * Shown on the idea page and on the page of a model made from the idea. A checkbox
 * ticks a task (done) or re-opens it; the operator adds, edits, drops and deletes
 * tasks. A read-only member only sees them.
 */
import { useState, type FormEvent, type ReactNode } from 'react'
import { ListTodo, Pencil, Trash2 } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import {
  useCreateIdeaTask,
  useDeleteIdeaTask,
  useIdeaTasks,
  useUpdateIdeaTask,
} from '@/hooks/useIdeas'
import { apiErrorDetail } from '@/lib/apiError'
import { cn } from '@/lib/utils'
import {
  IDEA_TASK_STEPS,
  type IdeaTask,
  type IdeaTaskStatus,
  type IdeaTaskStep,
} from '@/types/idea'

const STATUS_LABELS: Record<IdeaTaskStatus, string> = {
  open: 'Ouverte',
  in_progress: 'En cours',
  done: 'Faite',
  dropped: 'Abandonnée',
}

const SELECT_CLASS = 'h-8 rounded border bg-background px-2 text-sm'

function openLabel(count: number): string {
  return count === 1 ? '1 tâche ouverte' : `${count} tâches ouvertes`
}

function closedOn(task: IdeaTask): string | null {
  if (!task.closed_at) return null
  return new Date(task.closed_at).toLocaleDateString('fr-FR')
}

function StepSelect({
  value,
  onChange,
  label,
}: {
  value: IdeaTaskStep | ''
  onChange: (value: IdeaTaskStep | '') => void
  label: string
}) {
  return (
    <select
      aria-label={label}
      className={SELECT_CLASS}
      value={value}
      onChange={(e) => onChange(e.target.value as IdeaTaskStep | '')}
    >
      <option value="">Sans étape</option>
      {IDEA_TASK_STEPS.map((step) => (
        <option key={step} value={step}>
          {step}
        </option>
      ))}
    </select>
  )
}

interface TaskRowProps {
  ideaId: string
  task: IdeaTask
  canWrite: boolean
}

function TaskRow({ ideaId, task, canWrite }: TaskRowProps) {
  const update = useUpdateIdeaTask(ideaId)
  const remove = useDeleteIdeaTask(ideaId)
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(task.title)
  const [body, setBody] = useState(task.body ?? '')
  const [step, setStep] = useState<IdeaTaskStep | ''>(task.step ?? '')
  const [error, setError] = useState<string | null>(null)

  const closed = task.status === 'done' || task.status === 'dropped'
  const fail = (e: unknown) => setError(apiErrorDetail(e))
  const save = (data: Parameters<typeof update.mutate>[0]) =>
    update.mutate(data, { onError: fail, onSuccess: () => setError(null) })

  const submitEdit = (event: FormEvent) => {
    event.preventDefault()
    if (!title.trim()) {
      setError('Le titre est obligatoire.')
      return
    }
    update.mutate(
      { taskId: task.id, title: title.trim(), body: body.trim() || null, step: step || null },
      {
        onError: fail,
        onSuccess: () => {
          setError(null)
          setEditing(false)
        },
      },
    )
  }

  if (editing) {
    return (
      <li className="rounded border p-2">
        <form className="space-y-2" onSubmit={submitEdit}>
          <Input
            aria-label="Titre de la tâche"
            value={title}
            maxLength={200}
            onChange={(e) => setTitle(e.target.value)}
          />
          <Textarea
            aria-label="Détails de la tâche"
            value={body}
            rows={3}
            onChange={(e) => setBody(e.target.value)}
          />
          <div className="flex flex-wrap items-center gap-2">
            <StepSelect value={step} onChange={setStep} label="Étape de la tâche" />
            <Button type="submit" size="sm" disabled={update.isPending}>
              Enregistrer
            </Button>
            <Button type="button" size="sm" variant="ghost" onClick={() => setEditing(false)}>
              Annuler
            </Button>
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
        </form>
      </li>
    )
  }

  return (
    <li className="flex items-start gap-3 rounded border p-2" data-testid={`task-${task.id}`}>
      <Checkbox
        className="mt-1"
        checked={task.status === 'done'}
        disabled={!canWrite || update.isPending}
        aria-label={
          task.status === 'done'
            ? `Rouvrir « ${task.title} »`
            : `Marquer « ${task.title} » comme faite`
        }
        onCheckedChange={(checked) =>
          save({ taskId: task.id, status: checked === true ? 'done' : 'open' })
        }
      />
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className={cn('font-medium', closed && 'text-muted-foreground line-through')}>
            {task.title}
          </span>
          {task.step && <Badge variant="outline">{task.step}</Badge>}
          {task.status === 'in_progress' && <Badge variant="secondary">En cours</Badge>}
          {closed && (
            <span className="text-xs text-muted-foreground">
              {STATUS_LABELS[task.status]}
              {closedOn(task) ? ` le ${closedOn(task)}` : ''}
            </span>
          )}
        </div>
        {task.body && task.body !== task.title && (
          <p className="line-clamp-3 whitespace-pre-line text-sm text-muted-foreground">
            {task.body}
          </p>
        )}
        {error && <p className="text-sm text-destructive">{error}</p>}
      </div>
      {canWrite && (
        <div className="flex shrink-0 items-center gap-1">
          <select
            aria-label={`Statut de « ${task.title} »`}
            className={SELECT_CLASS}
            value={task.status}
            disabled={update.isPending}
            onChange={(e) => save({ taskId: task.id, status: e.target.value as IdeaTaskStatus })}
          >
            {(Object.keys(STATUS_LABELS) as IdeaTaskStatus[]).map((s) => (
              <option key={s} value={s}>
                {STATUS_LABELS[s]}
              </option>
            ))}
          </select>
          <Button
            size="icon"
            variant="ghost"
            aria-label={`Modifier « ${task.title} »`}
            onClick={() => setEditing(true)}
          >
            <Pencil className="h-4 w-4" aria-hidden />
          </Button>
          <Button
            size="icon"
            variant="ghost"
            aria-label={`Supprimer « ${task.title} »`}
            disabled={remove.isPending}
            onClick={() => remove.mutate(task.id, { onError: fail })}
          >
            <Trash2 className="h-4 w-4" aria-hidden />
          </Button>
        </div>
      )}
    </li>
  )
}

function AddTaskForm({ ideaId }: { ideaId: string }) {
  const create = useCreateIdeaTask(ideaId)
  const [title, setTitle] = useState('')
  const [step, setStep] = useState<IdeaTaskStep | ''>('')
  const [error, setError] = useState<string | null>(null)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (!title.trim()) {
      setError('Le titre est obligatoire.')
      return
    }
    create.mutate(
      { title: title.trim(), step: step || null },
      {
        onSuccess: () => {
          setTitle('')
          setStep('')
          setError(null)
        },
        onError: (e) => setError(apiErrorDetail(e)),
      },
    )
  }

  return (
    <form className="space-y-1" onSubmit={submit}>
      <div className="flex flex-wrap items-center gap-2">
        <Input
          aria-label="Nouvelle tâche"
          placeholder="Nouvelle tâche…"
          className="min-w-[12rem] flex-1"
          value={title}
          maxLength={200}
          onChange={(e) => setTitle(e.target.value)}
        />
        <StepSelect value={step} onChange={setStep} label="Étape de la nouvelle tâche" />
        <Button type="submit" size="sm" disabled={create.isPending}>
          Ajouter
        </Button>
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
    </form>
  )
}

export interface IdeaTasksPanelProps {
  ideaId: string
  canWrite: boolean
  /** Shown under the title, e.g. "De l'idée …" on a model page. */
  subtitle?: ReactNode
}

export function IdeaTasksPanel({ ideaId, canWrite, subtitle }: IdeaTasksPanelProps) {
  const [showAll, setShowAll] = useState(false)
  const { tasks, openCount, total, isLoading, error } = useIdeaTasks(
    ideaId,
    showAll ? {} : { status: 'unfinished' },
  )

  return (
    <Card>
      <CardHeader className="space-y-1 pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2 text-base">
            <ListTodo className="h-4 w-4" aria-hidden />
            Tâches
            <Badge variant={openCount > 0 ? 'default' : 'outline'}>{openLabel(openCount)}</Badge>
          </CardTitle>
          <div className="flex gap-1" role="group" aria-label="Filtrer les tâches">
            <Button
              size="sm"
              variant={showAll ? 'ghost' : 'secondary'}
              aria-pressed={!showAll}
              onClick={() => setShowAll(false)}
            >
              Ouvertes
            </Button>
            <Button
              size="sm"
              variant={showAll ? 'secondary' : 'ghost'}
              aria-pressed={showAll}
              onClick={() => setShowAll(true)}
            >
              Toutes ({total})
            </Button>
          </div>
        </div>
        {subtitle}
      </CardHeader>
      <CardContent className="space-y-3">
        {isLoading && <p className="text-sm text-muted-foreground">Chargement…</p>}
        {error && (
          <p className="text-sm text-destructive">
            Les tâches n’ont pas pu être chargées : {apiErrorDetail(error)}
          </p>
        )}
        {!isLoading && !error && tasks.length === 0 && (
          <p className="text-sm text-muted-foreground">
            {showAll || total === 0 ? 'Aucune tâche.' : 'Aucune tâche ouverte.'}
          </p>
        )}
        {tasks.length > 0 && (
          <ul className="space-y-2">
            {tasks.map((task) => (
              <TaskRow key={task.id} ideaId={ideaId} task={task} canWrite={canWrite} />
            ))}
          </ul>
        )}
        {canWrite && <AddTaskForm ideaId={ideaId} />}
      </CardContent>
    </Card>
  )
}

/** The source idea's tasks on the page of a model made from it (US5); nothing otherwise. */
export function SourceIdeaTasks({
  ideaId,
  ideaTitle,
  canWrite,
}: {
  ideaId?: string | null
  ideaTitle?: string | null
  canWrite: boolean
}) {
  if (!ideaId) return null
  return (
    <IdeaTasksPanel
      ideaId={ideaId}
      canWrite={canWrite}
      subtitle={
        <p className="text-sm text-muted-foreground">
          Tâches de l’idée {ideaTitle ? `« ${ideaTitle} »` : 'd’origine'}
        </p>
      }
    />
  )
}
