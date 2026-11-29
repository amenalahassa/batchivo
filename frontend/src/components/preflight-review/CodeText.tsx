/**
 * Text with Preflight codes as links (spec 014): "le col de PSV3-P01.13 casse".
 *
 * A code that names something in the review is a button calling `onCode`; one
 * it does not know stays plain code text. Without `onCode`, codes are only
 * highlighted (e.g. inside another button, where a link cannot sit).
 */
import { Fragment } from 'react'

import { CODE_IN_TEXT, type ResolvedCode } from './reviewCodes'

export interface CodeTextProps {
  text: string
  resolve?: (code: string) => ResolvedCode | null
  onCode?: (code: string) => void
}

export function CodeText({ text, resolve, onCode }: CodeTextProps) {
  const pieces: (string | { code: string })[] = []
  let last = 0
  for (const match of text.matchAll(CODE_IN_TEXT)) {
    const at = match.index ?? 0
    if (at > last) pieces.push(text.slice(last, at))
    pieces.push({ code: match[0] })
    last = at + match[0].length
  }
  if (last < text.length) pieces.push(text.slice(last))

  return (
    <>
      {pieces.map((piece, i) => {
        if (typeof piece === 'string') return <Fragment key={i}>{piece}</Fragment>
        const resolved = resolve?.(piece.code) ?? null
        if (resolved && onCode) {
          return (
            <button
              key={i}
              type="button"
              title={resolved.title}
              aria-label={`Code ${piece.code} : ${resolved.title}`}
              onClick={(event) => {
                event.stopPropagation()
                onCode(piece.code)
              }}
              className="rounded bg-primary/10 px-0.5 font-mono text-[0.95em] text-primary underline decoration-dotted hover:bg-primary/20"
            >
              {piece.code}
            </button>
          )
        }
        return (
          <code key={i} title={resolved?.title} className="rounded bg-muted px-0.5 text-[0.95em]">
            {piece.code}
          </code>
        )
      })}
    </>
  )
}
