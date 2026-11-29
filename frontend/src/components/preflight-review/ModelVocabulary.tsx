/**
 * A model's vocabulary (spec 015): how its parts are named, level by level, with
 * this model's own codes as examples, then every code by sub-model.
 * Convention: `.claude/skills/preflight/kb/nomenclature.md`.
 */
import { Link } from '@tanstack/react-router'

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { useModelVocabulary } from '@/hooks/usePreflightReviews'

import { type VocabularyData, type VocabularyPiece, vocabularyLevels } from './reviewCodes'

const pieceName = (p: VocabularyPiece) => p.name || p.label

function CodeChip({ code, onCode }: { code: string; onCode?: (code: string) => void }) {
  if (!onCode) return <code className="rounded bg-muted px-1 font-mono text-xs">{code}</code>
  return (
    <button
      type="button"
      onClick={() => onCode(code)}
      className="rounded bg-primary/10 px-1 font-mono text-xs text-primary underline decoration-dotted hover:bg-primary/20"
    >
      {code}
    </button>
  )
}

export function ModelVocabulary({ vocabulary, onCode }: { vocabulary: VocabularyData; onCode?: (code: string) => void }) {
  const v = vocabulary
  const groups = [
    ...v.submodels.map((s) => ({ ...s, pieces: v.pieces.filter((p) => p.submodel_code === s.code) })),
    {
      code: null as string | null,
      name: 'Hors sous-modèle',
      pieces: v.pieces.filter((p) => !p.submodel_code || !v.submodels.some((s) => s.code === p.submodel_code)),
    },
  ].filter((g) => g.pieces.length > 0)

  return (
    <div className="space-y-4 text-sm">
      <p>
        Chaque élément de <strong>{v.model_name || v.model_code}</strong> a un nom et un code. Écris le code
        dans un commentaire (« le col de {v.pieces.find((p) => p.bodies?.length)?.bodies?.[0]?.code ?? `${v.model_code}-P01`}
        :col casse ») : l’agent et la revue savent exactement de quoi tu parles.
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm" aria-label="Niveaux de code">
          <thead className="text-xs text-muted-foreground">
            <tr>
              <th className="py-1 pr-3 font-medium">Niveau</th>
              <th className="py-1 pr-3 font-medium">Forme</th>
              <th className="py-1 font-medium">Exemple de ce modèle</th>
            </tr>
          </thead>
          <tbody>
            {vocabularyLevels(v).map((l) => (
              <tr key={l.level} className="border-t align-top">
                <td className="py-1.5 pr-3">
                  <span className="font-medium">{l.level}</span>
                  <span className="block text-xs text-muted-foreground">{l.what}</span>
                </td>
                <td className="py-1.5 pr-3 font-mono text-xs">{l.pattern}</td>
                <td className="py-1.5">
                  {l.example ? (
                    <>
                      <CodeChip code={l.example.code} onCode={onCode} /> = {l.example.meaning}
                    </>
                  ) : (
                    <span className="text-xs text-muted-foreground">aucun dans ce modèle</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="list-disc space-y-0.5 pl-5 text-xs text-muted-foreground">
        <li>Lettres et chiffres en majuscules, la zone en minuscules après « : ».</li>
        <li>Un code ne change pas d’une version de la CAO à l’autre et n’est jamais réutilisé.</li>
        <li>Une position (avant/arrière, gauche/droite, haut/bas) se lit par rapport aux éléments du même type.</li>
      </ul>
      <section aria-label="Codes du modèle" className="space-y-3">
        <h3 className="text-sm font-semibold">Tous les codes</h3>
        {groups.map((g) => (
          <div key={g.code ?? 'rest'} className="space-y-1">
            <p className="text-xs font-medium text-muted-foreground">
              {g.code ? <CodeChip code={g.code} onCode={onCode} /> : null} {g.name}
            </p>
            <ul className="space-y-1">
              {g.pieces.map((p) => (
                <li key={p.code}>
                  <CodeChip code={p.code} onCode={onCode} /> {pieceName(p)}
                  {(p.bodies ?? []).length > 0 && (
                    <details className="ml-4 text-xs">
                      <summary className="cursor-pointer text-muted-foreground">
                        {p.bodies?.length} corps
                      </summary>
                      <ul className="ml-2 space-y-0.5">
                        {p.bodies?.map((b) => (
                          <li key={b.code}>
                            <CodeChip code={b.code} onCode={onCode} /> {b.name}
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>
    </div>
  )
}

/** On a model's page: its vocabulary, when one of its Preflight reviews has codes. */
export function ModelVocabularySection({ modelId }: { modelId: string }) {
  const { vocabulary } = useModelVocabulary(modelId)
  if (!vocabulary) return null
  return (
    <Card>
      <CardHeader>
        <CardTitle>Vocabulaire</CardTitle>
        <CardDescription>
          Comment nommer chaque pièce de ce modèle, d’après la revue{' '}
          <Link
            to="/preflight-reviews/$reviewId"
            params={{ reviewId: vocabulary.review_id }}
            className="text-primary underline"
          >
            {vocabulary.review_title}
          </Link>
          .
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ModelVocabulary vocabulary={vocabulary} />
      </CardContent>
    </Card>
  )
}
