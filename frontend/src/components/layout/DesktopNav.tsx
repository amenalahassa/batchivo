/**
 * Desktop top-bar navigation that never overflows the page (bugcap #62).
 *
 * The nav takes the width the header leaves it, shows the entries that fit and
 * moves the rest into a "More" menu. Widths are measured on an invisible copy of
 * every entry, so the result does not depend on which ones are currently shown,
 * and re-measured whenever the nav is resized.
 */
import { forwardRef, useCallback, useLayoutEffect, useRef, useState } from 'react'
import type * as React from 'react'
import { Link } from '@tanstack/react-router'
import { ChevronDown, type LucideIcon } from 'lucide-react'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { cn } from '@/lib/utils'

import { fitCount } from './navOverflow'

export interface DesktopNavItem {
  path: string
  label: string
  icon: LucideIcon
  exact?: boolean
  badge?: number
}

interface DesktopNavProps {
  items: DesktopNavItem[]
  isActive: (path: string, exact?: boolean) => boolean
  className?: string
}

/** `gap-1` between buttons. */
const GAP = 4

function badgeText(n: number) {
  return n > 9 ? '9+' : String(n)
}

function NavButton({ item, active }: { item: DesktopNavItem; active: boolean }) {
  const Icon = item.icon
  return (
    <Button variant={active ? 'default' : 'ghost'} size="sm" asChild className="relative shrink-0">
      <Link to={item.path}>
        <Icon className="w-4 h-4" />
        <span className="ml-2 whitespace-nowrap">{item.label}</span>
        {item.badge ? (
          <Badge
            variant="destructive"
            className="absolute -top-1 -right-1 h-5 w-5 flex items-center justify-center p-0 text-xs"
          >
            {badgeText(item.badge)}
          </Badge>
        ) : null}
      </Link>
    </Button>
  )
}

type MoreButtonProps = React.ComponentPropsWithoutRef<typeof Button> & {
  active?: boolean
  badge?: number
}

/** Forwards ref and props: it is the dropdown's trigger (`asChild`). */
const MoreButton = forwardRef<HTMLButtonElement, MoreButtonProps>(function MoreButton(
  { active, badge, className, ...props },
  ref
) {
  return (
    <Button
      ref={ref}
      variant={active ? 'default' : 'ghost'}
      size="sm"
      className={cn('relative shrink-0', className)}
      {...props}
    >
      <span className="whitespace-nowrap">More</span>
      <ChevronDown className="ml-1 w-4 h-4" />
      {badge ? (
        <Badge
          variant="destructive"
          className="absolute -top-1 -right-1 h-5 w-5 flex items-center justify-center p-0 text-xs"
        >
          {badgeText(badge)}
        </Badge>
      ) : null}
    </Button>
  )
})

export function DesktopNav({ items, isActive, className }: DesktopNavProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const measureRef = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(items.length)

  const measure = useCallback(() => {
    const container = containerRef.current
    const row = measureRef.current
    if (!container || !row) return
    const widths = Array.from(row.children).map((c) => (c as HTMLElement).offsetWidth)
    const moreWidth = widths.pop() ?? 0
    setVisible(fitCount(widths, container.clientWidth, moreWidth, GAP))
  }, [])

  const itemsKey = items.map((i) => `${i.path}:${i.label}:${i.badge ?? ''}`).join('|')
  useLayoutEffect(() => {
    measure()
    const container = containerRef.current
    const observer = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => measure()) : null
    if (container) observer?.observe(container)
    window.addEventListener('resize', measure)
    return () => {
      observer?.disconnect()
      window.removeEventListener('resize', measure)
    }
  }, [measure, itemsKey])

  const shown = items.slice(0, visible)
  const overflow = items.slice(visible)
  const overflowActive = overflow.some((i) => isActive(i.path, i.exact))
  const overflowBadge = overflow.reduce((sum, i) => sum + (i.badge ?? 0), 0)

  return (
    <nav
      ref={containerRef}
      aria-label="Main"
      // min-w-0 + overflow-clip: the nav can only ever be as wide as the header
      // leaves it. `clip`, not `hidden`: a hidden overflow is still a scroll
      // container, and focus could scroll the entries out of view. py-1 keeps the
      // badges (-top-1) inside the clip.
      className={cn('relative min-w-0 flex-1 items-center gap-1 overflow-clip py-1', className)}
    >
      {shown.map((item) => (
        <NavButton key={item.path} item={item} active={isActive(item.path, item.exact)} />
      ))}
      {overflow.length > 0 && (
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <MoreButton active={overflowActive} badge={overflowBadge} />
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="max-h-[70vh] overflow-y-auto">
            {overflow.map((item) => {
              const Icon = item.icon
              const active = isActive(item.path, item.exact)
              return (
                <DropdownMenuItem key={item.path} asChild>
                  <Link
                    to={item.path}
                    aria-current={active ? 'page' : undefined}
                    className={cn('flex w-full items-center gap-2', active && 'font-semibold')}
                  >
                    <Icon className="w-4 h-4" />
                    <span className="flex-1">{item.label}</span>
                    {item.badge ? <Badge variant="destructive">{badgeText(item.badge)}</Badge> : null}
                  </Link>
                </DropdownMenuItem>
              )
            })}
          </DropdownMenuContent>
        </DropdownMenu>
      )}

      {/* Invisible copy of every entry plus "More", measured to decide what fits. */}
      <div aria-hidden="true" className="invisible pointer-events-none absolute left-0 top-0 h-0 w-0 overflow-clip">
        <div ref={measureRef} data-testid="nav-measure" className="flex w-max gap-1">
          {items.map((item) => (
            <NavButton key={item.path} item={item} active={false} />
          ))}
          <MoreButton tabIndex={-1} />
        </div>
      </div>
    </nav>
  )
}
