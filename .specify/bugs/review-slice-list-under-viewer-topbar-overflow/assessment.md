# Bug Assessment: Slicing plates slide under the viewer, and the top bar makes the page scroll sideways

- **Slug**: review-slice-list-under-viewer-topbar-overflow
- **Created**: 2026-11-28
- **Source**: pasted text (local bugcap #62), two screen recordings
- **Verdict**: valid (two bugs)
- **Severity**: medium

## Report (verbatim or summarized)

bugcap #62 (user, French): "dans l'onglet tranchage, on voit la liste des tranchages qui passe en dessous du visualiseur et ensuite, le nombre d'element dans le menu dans la top bar fait la page deborder et faire l'user scroller sur l'horizontale"

1. In a preflight review's "Tranchage" tab, the list of sliced files and plates slides under the toolpath viewer when the page scrolls.
2. The top bar has so many entries that the page is wider than the window: the user has to scroll horizontally.

## Symptom

1. Scrolling the "Tranchage" tab on a wide screen: the viewer stays pinned at the top of the window while the plate cards scroll up into it, behind and through it (the empty viewer is translucent, so the cards show through the "Choisis une plaque…" placeholder). The plates in the middle of the list can only be clicked through the viewer.
2. At 1280 px (the recording), the nav buttons squeeze their labels under their icons and the header is still wider than the window: a horizontal scrollbar appears on every page, and the left of the header (logo, Dashboard, Products) is off-screen until the user scrolls left.

## Reproduction

1. Open a preflight review with several sliced files (e.g. 10 plates) → tab "Tranchage" → scroll down at ≥ 1024 px.
2. On any page at 1024–1600 px with a tenant whose modules list ~15 entries (Dashboard … Ideas): `document.documentElement.scrollWidth > clientWidth`.

## Suspected Code Paths

- `frontend/src/components/preflight-review/ReviewPage.tsx:393-423` — slice tab: the left column holds the viewer frame (`lg:sticky lg:top-2 lg:z-10`, `bg-muted/30`) **and**, below it in the same column, `PlateList`. A sticky element pins inside its own column, so the siblings that follow it scroll under it.
- `frontend/src/components/layout/AppLayout.tsx:165-201` — desktop nav: `hidden lg:flex items-center gap-1`, one button per module route with icon + label, no `min-w-0`, no wrapping, no overflow handling. With ~15 routes (+ Settings, Help, e-mail, Logout on the right, all `flex-shrink-0`) the header row is ~1600 px wide and pushes the document width past the viewport from `lg` (1024 px) up.

## Root Cause Hypothesis

1. The viewer was made sticky (like the 3D-model tab, where nothing scrolls below it in the column) but the plate list was placed under it in the same column, so the list scrolls beneath the pinned viewer. Confidence: **high**.
2. The desktop nav renders every module route inline and nothing limits it to the space the header has; the module list grew (Scenarios, Queue, Fleet, Ideas, Packaging…) past what fits at common widths. Confidence: **high**.

## Proposed Remediation

**Preferred**:
1. Do not pin the slice viewer: the viewer frame flows in its column and the plate list follows it below without overlap (opaque background). The items panel stays in the right column.
2. A "priority+" desktop nav: the nav takes the free width (`min-w-0 flex-1 overflow-hidden`), measures its entries, shows those that fit and moves the rest into a "More" dropdown (shadcn `DropdownMenu`), highlighted when the current page is one of them. Settings/Help/Logout become icon-only and the e-mail is hidden below `xl` to leave room. Every entry stays reachable; the mobile sheet is unchanged.

**Alternatives**:
- Let the nav wrap onto two or three lines (`flex-wrap`): simplest, but a three-line header on a laptop.
- Show the hamburger sheet up to `2xl`: no overflow, but hides every entry behind a click on most laptops.
- Move the plate list to the right column above the items: keeps the viewer pinned, but makes the right column very long.

**Files likely to change**:
- `frontend/src/components/preflight-review/ReviewPage.tsx`, `ReviewPage.test.tsx`
- `frontend/src/components/layout/AppLayout.tsx`
- `frontend/src/components/layout/DesktopNav.tsx` (new), `DesktopNav.test.tsx` (new), `navOverflow.ts` + test (new)

**Tests to add or update**:
- Slice tab: the viewer frame is not sticky/overlaid, and the plate list is rendered after it.
- Nav fit logic: all entries fit → no "More"; not enough room → the first that fit plus "More" with room for its button.
- DesktopNav: with a narrow nav, the overflow entries are in the "More" menu and still navigable; "More" is highlighted when the current page is inside it; with room, no "More".

## Risks & Considerations

- Measuring needs layout: jsdom has none, so the component test stubs widths; the browser check at 1280 / 1024 / 768 px is the real proof.
- The order badge (pending orders) must stay visible when Orders overflows into "More".
- `overflow-hidden` on the nav must not clip the badge (`-top-1`).

## Open Questions

- None blocking.
