/** The top bar keeps to the window: entries that do not fit go to "More" (bugcap #62). */
import { forwardRef, type ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import userEvent from '@testing-library/user-event'
import { Box, Package, ShoppingBag } from 'lucide-react'

import { render, screen, within } from '@/test/test-utils'

import { DesktopNav, type DesktopNavItem } from './DesktopNav'

vi.mock('@tanstack/react-router', () => ({
  Link: forwardRef<HTMLAnchorElement, { to: string; children: ReactNode }>(function Link(
    { to, children, ...props },
    ref
  ) {
    return (
      <a ref={ref} href={to} {...props}>
        {children}
      </a>
    )
  }),
}))

const ITEMS: DesktopNavItem[] = [
  { path: '/dashboard', label: 'Dashboard', icon: Box, exact: true },
  { path: '/products', label: 'Products', icon: Package },
  { path: '/models', label: 'Models', icon: Box },
  { path: '/printers', label: 'Printers', icon: Box },
  { path: '/orders', label: 'Orders', icon: ShoppingBag, badge: 3 },
]

/** jsdom has no layout: give each measured button 100px and the nav `navWidth`. */
let navWidth = 0
const original = {
  offsetWidth: Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'offsetWidth'),
  clientWidth: Object.getOwnPropertyDescriptor(Element.prototype, 'clientWidth'),
}
beforeEach(() => {
  Object.defineProperty(HTMLElement.prototype, 'offsetWidth', {
    configurable: true,
    get(this: HTMLElement) {
      return this.parentElement?.dataset.testid === 'nav-measure' ? 100 : 0
    },
  })
  Object.defineProperty(Element.prototype, 'clientWidth', {
    configurable: true,
    get(this: Element) {
      return this.tagName === 'NAV' ? navWidth : 0
    },
  })
})
afterEach(() => {
  if (original.offsetWidth) Object.defineProperty(HTMLElement.prototype, 'offsetWidth', original.offsetWidth)
  if (original.clientWidth) Object.defineProperty(Element.prototype, 'clientWidth', original.clientWidth)
})

const nav = () => screen.getByRole('navigation', { name: 'Main' })

describe('DesktopNav', () => {
  it('shows every entry inline when they fit, with no "More"', () => {
    navWidth = 1000
    render(<DesktopNav items={ITEMS} isActive={() => false} />)
    for (const item of ITEMS) {
      expect(within(nav()).getByRole('link', { name: new RegExp(item.label) })).toBeInTheDocument()
    }
    expect(within(nav()).queryByRole('button', { name: /More/ })).not.toBeInTheDocument()
  })

  it('moves the entries that do not fit into "More", where they stay reachable', async () => {
    // 5 x 100 + gaps > 330, so: More (100) + 2 entries (2 x 104) = 308 <= 330.
    navWidth = 330
    render(<DesktopNav items={ITEMS} isActive={() => false} />)
    expect(within(nav()).getAllByRole('link').map((a) => a.textContent)).toEqual(['Dashboard', 'Products'])

    const more = within(nav()).getByRole('button', { name: /More/ })
    // The order badge of an entry in "More" still shows on the button.
    expect(more).toHaveTextContent('3')

    await userEvent.setup({ delay: null }).click(more)
    const menu = await screen.findByRole('menu')
    expect(within(menu).getAllByRole('menuitem').map((m) => m.getAttribute('href'))).toEqual([
      '/models',
      '/printers',
      '/orders',
    ])
  })

  it('highlights "More" when the current page is one of its entries', async () => {
    navWidth = 330
    render(<DesktopNav items={ITEMS} isActive={(path) => path === '/printers'} />)
    const more = within(nav()).getByRole('button', { name: /More/ })
    expect(more.className).toMatch(/bg-primary/)

    await userEvent.setup({ delay: null }).click(more)
    const current = within(await screen.findByRole('menu')).getByRole('menuitem', { name: /Printers/ })
    expect(current).toHaveAttribute('aria-current', 'page')
  })

  it('can never be wider than the header leaves it', () => {
    navWidth = 1000
    render(<DesktopNav items={ITEMS} isActive={() => false} />)
    expect(nav().className).toMatch(/\bmin-w-0\b/)
    expect(nav().className).toMatch(/\boverflow-clip\b/)
  })
})
