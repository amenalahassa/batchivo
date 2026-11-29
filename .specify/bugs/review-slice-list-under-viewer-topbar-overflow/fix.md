# Bug Fix: Slicing plates slide under the viewer, and the top bar makes the page scroll sideways

- **Slug**: review-slice-list-under-viewer-topbar-overflow
- **Fixed**: 2026-11-28
- **Assessment**: ./assessment.md
- **Status**: applied

## Summary

1. The "Tranchage" tab's viewer is no longer sticky: it flows in its column with an opaque background and the plate list follows below it, so nothing scrolls underneath it.
2. The desktop top bar is a "priority+" nav (`DesktopNav`): it takes only the width the header leaves (`min-w-0 flex-1 overflow-clip`), measures an invisible copy of every entry, shows those that fit and puts the rest in a "More" dropdown (highlighted when the current page is in it; carries the order badge). Admin / Settings / Help / Logout are icon-only below `xl` and the e-mail shows from `2xl`, to leave the nav room. The mobile sheet (< `lg`) is unchanged.

## Changes

| File | Change | Notes |
|------|--------|-------|
| `frontend/src/components/preflight-review/ReviewPage.tsx` | modified | slice viewer frame: no `lg:sticky lg:z-10`, `bg-muted`, `role="region"` "Visualiseur de tranchage" |
| `frontend/src/components/layout/navOverflow.ts` | added | `fitCount` – how many entries fit, keeping room for "More" |
| `frontend/src/components/layout/DesktopNav.tsx` | added | measured nav + "More" dropdown, re-measured on resize |
| `frontend/src/components/layout/AppLayout.tsx` | modified | uses `DesktopNav`; compact right-hand section below `xl` |
| `frontend/src/components/preflight-review/ReviewPage.test.tsx` | added test | |
| `frontend/src/components/layout/DesktopNav.test.tsx`, `navOverflow.test.ts` | added | |

## Tests Added or Updated

- `ReviewPage.test.tsx::lays the plate list out below the slice viewer, not under a pinned viewer (bugcap #62)` — fails with the old sticky/translucent viewer (verified by restoring the old classes).
- `navOverflow.test.ts` (5): all fit → no "More"; overflow keeps room for "More"; only "More" fits; unmeasured; empty.
- `DesktopNav.test.tsx` (4): all inline with room; overflow entries in "More" and still navigable, badge on "More"; "More" highlighted for a current page inside it; nav cannot outgrow the header.

## Local Verification

- `npm test` → 163 files, 1810 tests passed. `npm run lint` → clean. `npm run typecheck` → clean.
- Browser (dev server :5173, backend :8001, e2e test tenant), on the review page: `scrollWidth == clientWidth` at 1440 (7 entries + More), 1280 (7 + More), 1024 (5 + More) and 768 (hamburger). The "More" menu opens and lists the rest (Runs … Ideas). In "Tranchage", the viewer is `position: static` and the first plate section starts below the viewer's bottom (1280 and 768).
- First browser pass found that `overflow-hidden` let focus scroll the nav's own content sideways (entries shifted out of view after opening "More"); switched to `overflow-clip` and isolated the measuring row in a zero-size clipped box. Re-checked: nav `scrollLeft` stays 0.

## Deviations from Assessment

- None.

## Follow-ups

- The nav buttons render their icon slightly above the label baseline (pre-existing button styling, visible in the recording too).
