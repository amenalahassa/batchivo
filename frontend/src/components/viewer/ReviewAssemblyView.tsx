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
import { useMemo, useState } from 'react'
import * as THREE from 'three'
import { Html } from '@react-three/drei'
import type { ThreeEvent } from '@react-three/fiber'
import { useQueries } from '@tanstack/react-query'

import {
  partKeysOf,
  pointAnchors,
  unionBounds,
  worstSeverityOnPart,
} from '@/components/preflight-review/reviewLogic'
import { SEVERITY_CLASS, SEVERITY_COLOR, itemLabel } from '@/components/preflight-review/reviewText'
import { partCodeLabel } from '@/components/preflight-review/reviewCodes'
import { reviewMeshQuery } from '@/hooks/usePreflightReviews'
import { cn } from '@/lib/utils'
import { meshBounds, type MeshData } from '@/lib/viewer/mesh'
import type { ReviewItem, ReviewPart, Severity, Vector3 } from '@/types/preflightReview'

import { localPick } from './pick'
import { ViewerCanvas } from './ViewerCanvas'

const BASE_COLOR = '#cbd5e1'
const SELECTED_PART_COLOR = '#2563eb'

export interface AssemblyViewProps {
  reviewId: string
  parts: ReviewPart[]
  items: ReviewItem[]
  selectedItem: ReviewItem | null
  selectedPartKey: string | null
  /** Parts a focused code names (spec 014), lit when no item is selected. */
  highlightKeys?: string[]
  /** Comment mode (spec 015): a click on a part reports the point instead of selecting it. */
  onPickPoint?: (partKey: string, position: Vector3, normal: Vector3) => void
  /** Where the comment being written will sit. */
  draftPoint?: Vector3 | null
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
  onHover,
}: {
  mesh: MeshData
  color: string
  opacity: number
  onClick: (event: ThreeEvent<MouseEvent>) => void
  onHover?: (on: boolean) => void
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
        onClick(event)
      }}
      onPointerOver={(event) => {
        event.stopPropagation()
        onHover?.(true)
      }}
      onPointerOut={() => onHover?.(false)}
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
  highlightKeys,
  onPickPoint,
  draftPoint,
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

  const [hovered, setHovered] = useState<string | null>(null)
  const [showCodes, setShowCodes] = useState(false)
  const highlighted = new Set(
    selectedItem
      ? partKeysOf(selectedItem)
      : highlightKeys && highlightKeys.length > 0
        ? highlightKeys
        : selectedPartKey
          ? [selectedPartKey]
          : []
  )
  const hoveredPart = parts.find((p) => p.key === hovered) ?? null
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
              onClick={(event) => {
                if (!onPickPoint) return onSelectPart(part.key)
                const pick = localPick(event)
                onPickPoint(part.key, pick.position, pick.normal)
              }}
              onHover={(on) => setHovered((current) => (on ? part.key : current === part.key ? null : current))}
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
        {draftPoint && (
          <Html position={draftPoint} zIndexRange={[50, 40]}>
            <span
              aria-hidden
              className="block h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-primary shadow"
            />
          </Html>
        )}
        {showCodes &&
          loaded.map(({ part, result }) => {
            const b = meshBounds(result.mesh)
            return (
              <Html
                key={`code-${part.key}`}
                position={[(b.min[0] + b.max[0]) / 2, (b.min[1] + b.max[1]) / 2, b.max[2]]}
                zIndexRange={[9, 5]}
              >
                <span className="pointer-events-none -translate-x-1/2 whitespace-nowrap rounded bg-background/85 px-1 font-mono text-[10px] shadow">
                  {part.code ?? part.label}
                </span>
              </Html>
            )
          })}
      </ViewerCanvas>
      <div className="pointer-events-none absolute bottom-2 left-2 right-2 flex items-end justify-between gap-2">
        <span className="rounded bg-background/85 px-2 py-1 text-xs shadow" aria-live="polite">
          {hoveredPart ? partCodeLabel(hoveredPart) : ''}
        </span>
        {parts.some((p) => p.code) && (
          <button
            type="button"
            aria-pressed={showCodes}
            onClick={() => setShowCodes((v) => !v)}
            className="pointer-events-auto rounded border bg-background/85 px-2 py-1 text-xs shadow hover:bg-background"
          >
            Codes
          </button>
        )}
      </div>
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
