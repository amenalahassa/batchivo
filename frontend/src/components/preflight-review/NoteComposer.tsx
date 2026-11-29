/**
 * Writing an operator comment (spec 015): on a piece, a plate, a sketch or the
 * whole review. The caller says where it sits (`target`) and may add fields
 * (a plate's object and layer); the composer holds the text and the optional
 * Preflight code the comment is about, and shows why the server refused it.
 */
import { type ReactNode, useId, useState } from 'react'

import { Button } from '@/components/ui/button'
import { apiErrorDetail } from '@/lib/apiError'

import { normalizeCode } from './reviewCodes'

export interface NoteComposerProps {
  /** Where the comment will sit, in words ("PSV3-P03 · Bras du haut, au point cliqué"). */
  target: string
  /** Codes to suggest; without any, the code field is hidden. */
  codes: { code: string; name: string }[]
  code: string
  onCodeChange: (code: string) => void
  busy?: boolean
  onSubmit: (body: string, code: string | undefined) => Promise<unknown>
  onCancel: () => void
  children?: ReactNode
}

export function NoteComposer({
  target,
  codes,
  code,
  onCodeChange,
  busy,
  onSubmit,
  onCancel,
  children,
}: NoteComposerProps) {
  const [body, setBody] = useState('')
  const [error, setError] = useState<string | null>(null)
  const listId = useId()

  const send = async () => {
    setError(null)
    try {
      await onSubmit(body.trim(), code.trim() ? normalizeCode(code) : undefined)
      setBody('')
    } catch (err) {
      setError(`Le commentaire n’a pas pu être ajouté : ${apiErrorDetail(err)}`)
    }
  }

  return (
    <form
      aria-label="Nouveau commentaire"
      className="space-y-2 rounded-lg border bg-card p-3 text-sm"
      onSubmit={(e) => {
        e.preventDefault()
        if (body.trim()) void send()
      }}
    >
      <p className="text-xs text-muted-foreground">
        Sur : <span className="font-medium text-foreground">{target}</span>
      </p>
      {children}
      {codes.length > 0 && (
        <label className="flex items-center gap-2 text-xs">
          <span className="text-muted-foreground">Code</span>
          <input
            aria-label="Code de la pièce"
            list={listId}
            value={code}
            placeholder="ex. PSV3-P03.2:col"
            onChange={(e) => onCodeChange(e.target.value)}
            className="h-8 w-48 rounded border bg-background px-2 font-mono text-xs"
          />
          <datalist id={listId}>
            {codes.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </datalist>
        </label>
      )}
      <textarea
        aria-label="Ton commentaire"
        value={body}
        onChange={(e) => setBody(e.target.value)}
        rows={3}
        className="w-full rounded border bg-background p-2"
        placeholder="Ce que tu vois, ce qu’il faut changer…"
      />
      {error && (
        <p role="alert" className="text-xs text-destructive">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" size="sm" disabled={busy || !body.trim()}>
          Envoyer
        </Button>
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          Annuler
        </Button>
      </div>
    </form>
  )
}
