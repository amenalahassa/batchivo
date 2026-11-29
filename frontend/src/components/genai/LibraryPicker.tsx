/**
 * Pick an object of the shop's library as a generation input (spec 016, US3).
 *
 * A searchable grid of named reference pictures; an object with a cut-out
 * offers both. The picked picture goes into the job's inputs as an ordinary
 * `{type: 'asset'}` reference, so nothing downstream changes.
 */
import { useState } from 'react'
import { Library, Loader2 } from 'lucide-react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { useLibrary } from '@/hooks/useGenAI'
import { cn } from '@/lib/utils'
import type { GenAIAsset, LibraryItem } from '@/types/genai'
import { AIBadge } from './AIBadge'
import { GenAIAssetImage } from './GenAIAssetImage'

export interface LibraryPick {
  item: LibraryItem
  /** The photo or the cut-out of the object. */
  asset: GenAIAsset
  /** "Phone" or "Phone (cut-out)". */
  label: string
}

interface LibraryPickerProps {
  onPick: (pick: LibraryPick) => void
  disabled?: boolean
}

export function LibraryPicker({ onPick, disabled }: LibraryPickerProps) {
  const [open, setOpen] = useState(false)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <button
          type="button"
          disabled={disabled}
          className="flex aspect-square flex-col items-center justify-center rounded-md border border-dashed text-xs text-muted-foreground"
        >
          <Library className="h-4 w-4" aria-hidden />
          Library
        </button>
      </DialogTrigger>
      <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-2xl">
        {open && (
          <LibraryBrowser
            onPick={(pick) => {
              onPick(pick)
              setOpen(false)
            }}
          />
        )}
      </DialogContent>
    </Dialog>
  )
}

function LibraryBrowser({ onPick }: { onPick: (pick: LibraryPick) => void }) {
  const [q, setQ] = useState('')
  const [tag, setTag] = useState<string | null>(null)
  const { items, isLoading } = useLibrary({
    q: q.trim() || undefined,
    tag: tag ?? undefined,
    limit: 100,
  })
  const tags = Array.from(new Set(items.flatMap((i) => i.tags))).sort()

  return (
    <>
      <DialogHeader>
        <DialogTitle>Object library</DialogTitle>
        <DialogDescription>Reference pictures of the shop, reusable in any generation.</DialogDescription>
      </DialogHeader>
      <Input
        aria-label="Search the library"
        placeholder="Search by name, description or tag"
        value={q}
        onChange={(e) => setQ(e.target.value)}
      />
      {(tags.length > 0 || tag) && (
        <div className="flex flex-wrap gap-1" aria-label="Tags">
          {(tag && !tags.includes(tag) ? [tag, ...tags] : tags).map((t) => (
            <button
              key={t}
              type="button"
              aria-pressed={tag === t}
              onClick={() => setTag(tag === t ? null : t)}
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
        <Loader2 className="mx-auto h-5 w-5 animate-spin" aria-label="Loading the library" />
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {q || tag
            ? 'No object matches.'
            : 'The library is empty. Save a result to the library to reuse it here.'}
        </p>
      ) : (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
          {items.map((item) => (
            <li key={item.id} className="space-y-1 rounded-md border p-2">
              <div className="relative">
                <GenAIAssetImage
                  path={item.asset.thumbnail_path ?? item.asset.file_path}
                  alt={item.name}
                  className="aspect-square w-full"
                />
                {item.ai_generated && <AIBadge className="absolute left-1 top-1" />}
              </div>
              <p className="truncate text-sm font-medium" title={item.name}>
                {item.name}
              </p>
              {item.tags.length > 0 && (
                <p className="truncate text-xs text-muted-foreground">{item.tags.join(' · ')}</p>
              )}
              <div className="flex gap-1">
                <Button
                  size="sm"
                  variant="outline"
                  className="flex-1"
                  aria-label={`Use the photo of ${item.name}`}
                  onClick={() => onPick({ item, asset: item.asset, label: item.name })}
                >
                  Photo
                </Button>
                {item.cutout && (
                  <Button
                    size="sm"
                    variant="outline"
                    className="flex-1"
                    aria-label={`Use the cut-out of ${item.name}`}
                    onClick={() =>
                      item.cutout &&
                      onPick({ item, asset: item.cutout, label: `${item.name} (cut-out)` })
                    }
                  >
                    Cut-out
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
