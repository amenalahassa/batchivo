/**
 * The review's model in 3D, split by part or print unit (spec 012, US1).
 *
 * Parts placed in the assembly are drawn together in their own (assembly)
 * coordinates; a standalone part is drawn alone. The selected item's parts
 * are drawn in its severity colour and the others faded; each point anchor is
 * a numbered pin. Clicking a part selects it, clicking a pin selects its item.
 * Meshes are parsed by the spec 004 worker. It lives with the viewer so that
 * three.js stays in the viewer's lazy chunk; the review page loads it with
 * `React.lazy`.
 */
import { useMemo } from 'react'
import * as THREE from 'three'
import { Html } from '@react-three/drei'
import { useQueries } from '@tanstack/react-query'

import {
  partKeysOf,
  pointAnchors,
  unionBounds,
  worstSeverityOnPart,
} from '@/components/preflight-review/reviewLogic'
import { SEVERITY_CLASS, SEVERITY_COLOR, itemLabel } from '@/components/preflight-review/reviewText'
import { reviewMeshQuery } from '@/hooks/usePreflightReviews'
import { cn } from '@/lib/utils'
import { meshBounds, type MeshData } from '@/lib/viewer/mesh'
import type { ReviewItem, ReviewPart, Severity } from '@/types/preflightReview'

import { ViewerCanvas } from './ViewerCanvas'

const BASE_COLOR = '#cbd5e1'
const SELECTED_PART_COLOR = '#2563eb'

export interface AssemblyViewProps {
  reviewId: string
  parts: ReviewPart[]
  items: ReviewItem[]
  selectedItem: ReviewItem | null
  selectedPartKey: string | null
  onSelectPart: (key: string) => void
  onSelectItem: (item: ReviewItem) => void
}

function tint(hex: string, amount: number): string {
  return `#${new THREE.Color(hex).lerp(new THREE.Color('#ffffff'), amount).getHexString()}`
}

function PartMesh({
  mesh,
  color,
  opacity,
  onClick,
}: {
  mesh: MeshData
  color: string
  opacity: number
  onClick: () => void
}) {
  const geometry = useMemo(() => {
    const g = new THREE.BufferGeometry()
    g.setAttribute('position', new THREE.BufferAttribute(mesh.positions, 3))
    g.computeVertexNormals()
    g.computeBoundingSphere()
    return g
  }, [mesh])
  return (
    <mesh
      geometry={geometry}
      onClick={(event) => {
        event.stopPropagation()
        onClick()
      }}
    >
      <meshStandardMaterial
        color={color}
        metalness={0.05}
        roughness={0.7}
        transparent={opacity < 1}
        opacity={opacity}
        depthWrite={opacity >= 1}
        side={THREE.DoubleSide}
      />
    </mesh>
  )
}

export function ReviewPin({
  item,
  selected,
  onSelect,
}: {
  item: ReviewItem
  selected: boolean
  onSelect: (item: ReviewItem) => void
}) {
  return (
    <button
      type="button"
      aria-label={`Épingle ${itemLabel(item.kind, item.number)} : ${item.title}`}
      title={item.title}
      onClick={() => onSelect(item)}
      className={cn(
        'flex -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full font-semibold shadow ring-2 ring-white',
        selected ? 'h-8 min-w-8 px-1.5 text-sm' : 'h-6 min-w-6 px-1 text-[11px]',
        item.severity ? SEVERITY_CLASS[item.severity as Severity] : 'bg-violet-600 text-white',
        item.status !== 'open' && !selected && 'opacity-50'
      )}
    >
      {itemLabel(item.kind, item.number)}
    </button>
  )
}

export function AssemblyView({
  reviewId,
  parts,
  items,
  selectedItem,
  selectedPartKey,
  onSelectPart,
  onSelectItem,
}: AssemblyViewProps) {
  const drawable = parts.filter((p) => p.has_file)
  const results = useQueries({ queries: drawable.map((part) => reviewMeshQuery(reviewId, part.key)) })

  const loaded = drawable
    .map((part, i) => ({ part, result: results[i]?.data }))
    .filter((r): r is { part: ReviewPart; result: { kind: 'mesh'; mesh: MeshData; reduced: boolean } } =>
      r.result?.kind === 'mesh'
    )
  const pending = results.filter((r) => r.isLoading).length
  const failed = results.filter((r) => r.isError).length

  const bounds = useMemo(
    () => unionBounds(loaded.map((l) => meshBounds(l.result.mesh))),
    // Recompute only when the set of loaded meshes changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [loaded.map((l) => l.part.key).join('|')]
  )

  const highlighted = new Set(selectedItem ? partKeysOf(selectedItem) : selectedPartKey ? [selectedPartKey] : [])
  const drawnKeys = new Set(loaded.map((l) => l.part.key))
  const pins = pointAnchors(items, drawnKeys)

  if (drawable.length === 0) {
    return <p className="p-6 text-sm text-muted-foreground">Aucun maillage n’a été publié pour ces pièces.</p>
  }
  if (!bounds) {
    return (
      <p className="p-6 text-sm text-muted-foreground" role="status">
        {failed > 0 ? 'Les maillages n’ont pas pu être chargés.' : `Chargement des pièces… (${drawable.length - pending}/${drawable.length})`}
      </p>
    )
  }

  const target: [number, number, number] = [
    (bounds.min[0] + bounds.max[0]) / 2,
    (bounds.min[1] + bounds.max[1]) / 2,
    (bounds.min[2] + bounds.max[2]) / 2,
  ]
  const extent = Math.max(...bounds.max.map((v, i) => v - bounds.min[i]))

  return (
    <div className="relative h-full w-full">
      <ViewerCanvas bed={null} target={target} extent={extent}>
        {loaded.map(({ part, result }) => {
          const worst = worstSeverityOnPart(items, part.key)
          const lit = highlighted.has(part.key)
          const color = lit
            ? selectedItem?.severity
              ? SEVERITY_COLOR[selectedItem.severity]
              : SELECTED_PART_COLOR
            : worst && highlighted.size === 0
              ? tint(SEVERITY_COLOR[worst], 0.55)
              : BASE_COLOR
          const opacity = highlighted.size > 0 && !lit ? 0.22 : 1
          return (
            <PartMesh
              key={part.key}
              mesh={result.mesh}
              color={color}
              opacity={opacity}
              onClick={() => onSelectPart(part.key)}
            />
          )
        })}
        {pins.map(({ item, anchor }) => (
          <Html
            key={`${item.id}-${anchor.id}`}
            position={anchor.position}
            zIndexRange={item.id === selectedItem?.id ? [40, 30] : [20, 10]}
          >
            <ReviewPin item={item} selected={item.id === selectedItem?.id} onSelect={onSelectItem} />
          </Html>
        ))}
      </ViewerCanvas>
      {(pending > 0 || failed > 0) && (
        <p className="absolute left-2 top-2 rounded bg-background/80 px-2 py-1 text-xs" role="status">
          {pending > 0 && `Chargement : ${pending} pièce(s)… `}
          {failed > 0 && `${failed} maillage(s) illisible(s).`}
        </p>
      )}
    </div>
  )
}

export default AssemblyView
