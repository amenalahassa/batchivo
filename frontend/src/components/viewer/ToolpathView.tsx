/**
 * Toolpaths drawn as line segments up to a chosen layer (spec 004, T041; FR-019).
 *
 * Each kind of extrusion the slicer marked (walls, infill, supports, brim,
 * skirt, prime tower, purge line) has its own colour and can be hidden. Layers
 * below the chosen one are drawn faint, the chosen layer bright; a click on the
 * chosen layer pins a note there, recording the layer (FR-025).
 */
import { useMemo } from 'react'
import * as THREE from 'three'

import { featureDrawRanges, splitByFeature, type Toolpath } from '@/lib/viewer/gcode'
import { featureInfo } from '@/lib/viewer/toolpathFeatures'
import { localPick, type PartPick } from './pick'

interface ToolpathViewProps {
  toolpath: Toolpath
  /** Index into `toolpath.layers` of the top layer shown. */
  layer: number
  /** Feature names (as in `toolpath.featureNames`) not to draw. */
  hidden?: ReadonlySet<string>
  onPick?: (pick: PartPick) => void
}

export function ToolpathView({ toolpath, layer, hidden, onPick }: ToolpathViewProps) {
  const features = useMemo(
    () =>
      splitByFeature(toolpath).map((path) => {
        // One attribute shared by the faint and bright geometries: no copy per layer.
        const attribute = new THREE.BufferAttribute(path.positions, 3)
        const faint = new THREE.BufferGeometry()
        faint.setAttribute('position', attribute)
        const bright = new THREE.BufferGeometry()
        bright.setAttribute('position', attribute)
        return { path, faint, bright, color: featureInfo(path.name).color }
      }),
    [toolpath]
  )

  const drawn = useMemo(
    () =>
      features
        .filter(({ path }) => !hidden?.has(path.name))
        .map(({ path, faint, bright, color }) => {
          const ranges = featureDrawRanges(path, layer)
          faint.setDrawRange(...ranges.below)
          bright.setDrawRange(...ranges.top)
          return { name: path.name, color, faint, bright }
        }),
    [features, hidden, layer]
  )

  return (
    <group>
      {drawn.map(({ name, color, faint, bright }) => (
        <group key={name || '-'}>
          <lineSegments geometry={faint}>
            <lineBasicMaterial color={color} transparent opacity={0.35} />
          </lineSegments>
          <lineSegments
            geometry={bright}
            onClick={(event) => {
              if (!onPick) return
              event.stopPropagation()
              const pick = localPick(event, layer)
              onPick({ ...pick, normal: [0, 0, 1] })
            }}
          >
            <lineBasicMaterial color={color} />
          </lineSegments>
        </group>
      ))}
    </group>
  )
}
