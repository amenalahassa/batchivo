/**
 * Save a generation result to the shop's object library, with a name and tags (spec 016).
 */
import { useState } from 'react'
import { BookmarkPlus, Loader2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { genaiError, useAddToLibrary } from '@/hooks/useGenAI'
import { refusalMessage } from './genaiText'
import { useGenAIRoles } from './useGenAIRoles'

interface SaveToLibraryProps {
  assetId: string
  defaultName?: string
}

/** "a, B ,, c" → ["a", "B", "c"]; the server lowercases and dedupes. */
function parseTags(text: string): string[] {
  return text
    .split(',')
    .map((t) => t.trim())
    .filter(Boolean)
}

export function SaveToLibrary({ assetId, defaultName = '' }: SaveToLibraryProps) {
  const { canGenerate } = useGenAIRoles()
  const add = useAddToLibrary()
  const [editing, setEditing] = useState(false)
  const [name, setName] = useState(defaultName)
  const [tags, setTags] = useState('')

  if (!canGenerate) return null
  if (add.isSuccess) {
    return <p className="text-xs text-muted-foreground">Saved to the library.</p>
  }
  if (!editing) {
    return (
      <Button size="sm" variant="outline" className="w-full" onClick={() => setEditing(true)}>
        <BookmarkPlus className="mr-1 h-4 w-4" aria-hidden />
        Save to library
      </Button>
    )
  }
  const save = () =>
    add.mutate({ asset_id: assetId, name: name.trim(), tags: parseTags(tags) })
  return (
    <form
      className="space-y-1"
      onSubmit={(e) => {
        e.preventDefault()
        save()
      }}
    >
      <Input
        aria-label="Object name"
        placeholder="Name, e.g. Phone"
        value={name}
        maxLength={120}
        onChange={(e) => setName(e.target.value)}
      />
      <Input
        aria-label="Object tags"
        placeholder="Tags, comma separated"
        value={tags}
        onChange={(e) => setTags(e.target.value)}
      />
      <Button type="submit" size="sm" className="w-full" disabled={!name.trim() || add.isPending}>
        {add.isPending && <Loader2 className="mr-1 h-4 w-4 animate-spin" aria-hidden />}
        Save
      </Button>
      {add.error && (
        <p className="text-xs text-destructive">{refusalMessage(genaiError(add.error))}</p>
      )}
    </form>
  )
}
