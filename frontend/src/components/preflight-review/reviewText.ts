/**
 * French wording of the Preflight review screens (spec 012, FR-014).
 */
import type { ItemKind, ItemStatus, ReviewEvent, Severity } from '@/types/preflightReview'

export const KIND_TEXT: Record<ItemKind, { one: string; many: string; letter: string }> = {
  finding: { one: 'Constat', many: 'Constats', letter: 'C' },
  suggestion: { one: 'Suggestion', many: 'Suggestions', letter: 'S' },
  question: { one: 'Question', many: 'Questions ouvertes', letter: 'Q' },
  note: { one: 'Note', many: 'Notes', letter: 'N' },
}

export const SEVERITY_TEXT: Record<Severity, string> = {
  blocking: 'Bloquant',
  high: 'Haute',
  medium: 'Moyenne',
  low: 'Basse',
  info: 'Info',
}

/** Pin and badge colours by severity (Tailwind classes). */
export const SEVERITY_CLASS: Record<Severity, string> = {
  blocking: 'bg-red-700 text-white',
  high: 'bg-red-500 text-white',
  medium: 'bg-amber-500 text-white',
  low: 'bg-sky-600 text-white',
  info: 'bg-slate-500 text-white',
}

/** Mesh colours of a highlighted part, by the worst severity on it. */
export const SEVERITY_COLOR: Record<Severity, string> = {
  blocking: '#b91c1c',
  high: '#ef4444',
  medium: '#f59e0b',
  low: '#0284c7',
  info: '#64748b',
}

export const STATUS_TEXT: Record<ItemStatus, string> = {
  open: 'Ouvert',
  accepted: 'Validé',
  rejected: 'Rejeté',
}

export const STATUS_CLASS: Record<ItemStatus, string> = {
  open: 'border-slate-300 text-slate-700 dark:text-slate-200',
  accepted: 'border-emerald-600 bg-emerald-50 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200',
  rejected: 'border-rose-600 bg-rose-50 text-rose-800 dark:bg-rose-950 dark:text-rose-200',
}

export function itemLabel(kind: ItemKind, number: number): string {
  return `${KIND_TEXT[kind].letter}${number}`
}

const dateFormat = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' })

export function formatWhen(iso: string | null | undefined): string {
  if (!iso) return ''
  return dateFormat.format(new Date(iso))
}

/** "3 h 13 min" from seconds; "—" when the slicer gave none. */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds == null) return '—'
  const minutes = Math.round(seconds / 60)
  const h = Math.floor(minutes / 60)
  const m = minutes % 60
  return h > 0 ? `${h} h ${String(m).padStart(2, '0')} min` : `${m} min`
}

/** "97,4 g" with the French decimal comma; "—" when unknown. */
export function formatGrams(grams: number | null | undefined): string {
  if (grams == null) return '—'
  return `${grams.toLocaleString('fr-FR', { maximumFractionDigits: 1 })} g`
}

const DECISION_VERB: Record<ItemStatus, string> = {
  accepted: 'a validé',
  rejected: 'a rejeté',
  open: 'a rouvert',
}

/** One line of history: who did what. */
export function eventHeadline(event: ReviewEvent): string {
  const who = event.author?.name ?? 'Quelqu’un'
  if (event.kind === 'decision' && event.status_to) return `${who} ${DECISION_VERB[event.status_to]}`
  return who
}

export const WARNING_TEXT: Record<string, string> = {
  not_support_traditional_timelapse: 'Timelapse traditionnel non pris en charge',
}

export function warningText(msg: string): string {
  return WARNING_TEXT[msg] ?? msg
}

/** "0:03,1" from seconds (tenths), for video times. */
export function formatTime(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return '—'
  const tenths = Math.round(seconds * 10)
  const m = Math.floor(tenths / 600)
  const s = (tenths % 600) / 10
  return `${m}:${s.toFixed(1).padStart(4, '0').replace('.', ',')}`
}

/** "41,3 N", "3,2 mm": a simulation reading with its unit; "—" when absent. */
export function formatValue(value: number | null | undefined, unit: string, digits = 1): string {
  if (value == null || !Number.isFinite(value)) return '—'
  return `${value.toLocaleString('fr-FR', { maximumFractionDigits: digits })} ${unit}`
}

/** The scenarios of `sim.py`, in the order they are shown. */
export const SCENARIO_ORDER = ['porter', 'balancer_avant', 'balancer_vertical', 'lacher', 'plier']

export const SCENARIO_TEXT: Record<string, string> = {
  porter: 'Porter',
  balancer_avant: 'Balancer vers l’avant',
  balancer_vertical: 'Balancer verticalement',
  lacher: 'Lâcher',
  plier: 'Plier',
}

export const SIM_EVENT_TEXT: Record<string, string> = {
  peak: 'Pic',
  release: 'Relâche',
  lost: 'Charge perdue',
  fold: 'Pliage',
}

export function scenarioText(scenario: string | null | undefined, fallback: string): string {
  return (scenario && SCENARIO_TEXT[scenario]) || fallback
}
