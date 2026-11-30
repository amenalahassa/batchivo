/**
 * Object library: browse, rename, retag and remove the shop's reference pictures (spec 016).
 *
 * The library is also reachable inside the generation dialog (LibraryPicker); this page is
 * where it is managed. Viewers browse; members and above edit and delete.
 */
import { useState } from 'react'
import { Library, Loader2, Pencil, Trash2 } from 'lucide-react'

import { AIBadge } from '@/components/genai/AIBadge'
import { GenAIAssetImage } from '@/components/genai/GenAIAssetImage'
import { refusalMessage } from '@/components/genai/genaiText'
import { useGenAIRoles } from '@/components/genai/useGenAIRoles'
import { AppLayout } from '@/components/layout/AppLayout'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog'
import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import {
  genaiError,
  useLibrary,
  useRemoveLibraryItem,
  useUpdateLibraryItem,
} from '@/hooks/useGenAI'
import { cn } from '@/lib/utils'
import type { LibraryItem } from '@/types/genai'

const PAGE_SIZE = 48

/** "a, B ,, c" → ["a", "B", "c"]; the server lowercases and dedupes. */
function parseTags(text: string): string[] {
  return text
    .split(',')
    .map((t) => t.trim())
    .filter(Boolean)
}

export function ObjectLibraryView() {
  const { canGenerate: canEdit } = useGenAIRoles()
  const [q, setQ] = useState('')
  const [tag, setTag] = useState<string | null>(null)
  const [skip, setSkip] = useState(0)
  const [editing, setEditing] = useState<LibraryItem | null>(null)
  const [deleting, setDeleting] = useState<LibraryItem | null>(null)
  const { items, total, isLoading, error } = useLibrary({
    q: q.trim() || undefined,
    tag: tag ?? undefined,
    skip,
    limit: PAGE_SIZE,
  })
  const tags = Array.from(new Set(items.flatMap((i) => i.tags))).sort()
  const shownTags = tag && !tags.includes(tag) ? [tag, ...tags] : tags

  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <h1 className="flex items-center gap-2 text-2xl font-bold">
          <Library className="h-6 w-6" aria-hidden />
          Object library
        </h1>
        <p className="text-sm text-muted-foreground">
          Named reference pictures of the shop, reusable as inputs in any generation.
        </p>
      </div>

      <Input
        aria-label="Search the library"
        placeholder="Search by name, description or tag"
        value={q}
        onChange={(e) => {
          setQ(e.target.value)
          setSkip(0)
        }}
        className="max-w-md"
      />
      {shownTags.length > 0 && (
        <div className="flex flex-wrap gap-1" aria-label="Tags">
          {shownTags.map((t) => (
            <button
              key={t}
              type="button"
              aria-pressed={tag === t}
              onClick={() => {
                setTag(tag === t ? null : t)
                setSkip(0)
              }}
              className={cn(
                'rounded-full border px-2 py-0.5 text-xs',
                tag === t && 'border-primary bg-primary text-primary-foreground'
              )}
            >
              {t}
            </button>
          ))}
        </div>
      )}

      {isLoading ? (
        <Loader2 className="mx-auto h-6 w-6 animate-spin" aria-label="Loading the library" />
      ) : error ? (
        <p className="text-sm text-destructive">
          {refusalMessage(genaiError(error)) ?? 'The library could not be loaded.'}
        </p>
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {q || tag
            ? 'No object matches.'
            : 'The library is empty. Save a generation result to the library to see it here.'}
        </p>
      ) : (
        <ul className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {items.map((item) => (
            <LibraryCard
              key={item.id}
              item={item}
              canEdit={canEdit}
              onEdit={() => setEditing(item)}
              onDelete={() => setDeleting(item)}
            />
          ))}
        </ul>
      )}

      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between text-sm">
          <span className="text-muted-foreground">
            {skip + 1}–{Math.min(skip + PAGE_SIZE, total)} of {total}
          </span>
          <div className="flex gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={skip === 0}
              onClick={() => setSkip(Math.max(0, skip - PAGE_SIZE))}
            >
              Previous
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={skip + PAGE_SIZE >= total}
              onClick={() => setSkip(skip + PAGE_SIZE)}
            >
              Next
            </Button>
          </div>
        </div>
      )}

      {editing && <EditDialog item={editing} onClose={() => setEditing(null)} />}
      {deleting && <DeleteDialog item={deleting} onClose={() => setDeleting(null)} />}
    </div>
  )
}

interface LibraryCardProps {
  item: LibraryItem
  canEdit: boolean
  onEdit: () => void
  onDelete: () => void
}

function LibraryCard({ item, canEdit, onEdit, onDelete }: LibraryCardProps) {
  return (
    <li className="space-y-2 rounded-md border p-3" aria-label={item.name}>
      <div className="grid grid-cols-2 gap-2">
        <figure className="relative space-y-1">
          <GenAIAssetImage
            path={item.asset.thumbnail_path ?? item.asset.file_path}
            alt={`Photo of ${item.name}`}
            className="aspect-square w-full"
          />
          {item.ai_generated && <AIBadge className="absolute left-1 top-1" />}
          <figcaption className="text-center text-xs text-muted-foreground">Photo</figcaption>
        </figure>
        <figure className="space-y-1">
          {item.cutout ? (
            <GenAIAssetImage
              path={item.cutout.thumbnail_path ?? item.cutout.file_path}
              alt={`Cut-out of ${item.name}`}
              className="aspect-square w-full"
            />
          ) : (
            <div className="flex aspect-square w-full items-center justify-center rounded-md border border-dashed text-xs text-muted-foreground">
              No cut-out
            </div>
          )}
          <figcaption className="text-center text-xs text-muted-foreground">Cut-out</figcaption>
        </figure>
      </div>
      <div>
        <p className="truncate font-medium" title={item.name}>
          {item.name}
        </p>
        {item.description && (
          <p className="line-clamp-2 text-xs text-muted-foreground">{item.description}</p>
        )}
        {item.tags.length > 0 && (
          <p className="truncate text-xs text-muted-foreground">{item.tags.join(' · ')}</p>
        )}
      </div>
      {canEdit && (
        <div className="flex gap-2">
          <Button
            size="sm"
            variant="outline"
            className="flex-1"
            aria-label={`Edit ${item.name}`}
            onClick={onEdit}
          >
            <Pencil className="mr-1 h-3 w-3" aria-hidden />
            Edit
          </Button>
          <Button
            size="sm"
            variant="outline"
            className="flex-1 text-destructive"
            aria-label={`Delete ${item.name}`}
            onClick={onDelete}
          >
            <Trash2 className="mr-1 h-3 w-3" aria-hidden />
            Delete
          </Button>
        </div>
      )}
    </li>
  )
}

function EditDialog({ item, onClose }: { item: LibraryItem; onClose: () => void }) {
  const update = useUpdateLibraryItem()
  const [name, setName] = useState(item.name)
  const [description, setDescription] = useState(item.description ?? '')
  const [tags, setTags] = useState(item.tags.join(', '))
  const [removeCutout, setRemoveCutout] = useState(false)

  const save = () =>
    update.mutate(
      {
        itemId: item.id,
        data: {
          name: name.trim(),
          description: description.trim() || null,
          tags: parseTags(tags),
          ...(removeCutout ? { cutout_asset_id: null } : {}),
        },
      },
      { onSuccess: onClose }
    )

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Edit {item.name}</DialogTitle>
          <DialogDescription>Rename, describe or retag this object.</DialogDescription>
        </DialogHeader>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault()
            save()
          }}
        >
          <div className="space-y-1">
            <Label htmlFor="library-name">Name</Label>
            <Input
              id="library-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={120}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="library-description">Description</Label>
            <Textarea
              id="library-description"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={3}
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="library-tags">Tags (comma-separated)</Label>
            <Input id="library-tags" value={tags} onChange={(e) => setTags(e.target.value)} />
          </div>
          {item.cutout && (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={removeCutout}
                onChange={(e) => setRemoveCutout(e.target.checked)}
              />
              Remove the cut-out
            </label>
          )}
          {update.error && (
            <p className="text-sm text-destructive">{refusalMessage(genaiError(update.error))}</p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim() || update.isPending}>
              {update.isPending && <Loader2 className="mr-1 h-4 w-4 animate-spin" aria-hidden />}
              Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function DeleteDialog({ item, onClose }: { item: LibraryItem; onClose: () => void }) {
  const remove = useRemoveLibraryItem()
  return (
    <AlertDialog open onOpenChange={(open) => !open && onClose()}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Delete {item.name} from the library?</AlertDialogTitle>
          <AlertDialogDescription>
            The object leaves the library; its pictures stay in past generations.
          </AlertDialogDescription>
        </AlertDialogHeader>
        {remove.error && (
          <p className="text-sm text-destructive">{refusalMessage(genaiError(remove.error))}</p>
        )}
        <AlertDialogFooter>
          <AlertDialogCancel>Cancel</AlertDialogCancel>
          <AlertDialogAction
            disabled={remove.isPending}
            onClick={(e) => {
              e.preventDefault()
              remove.mutate(item.id, { onSuccess: onClose })
            }}
          >
            Delete
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}

export function ObjectLibrary() {
  return (
    <AppLayout>
      <ObjectLibraryView />
    </AppLayout>
  )
}
