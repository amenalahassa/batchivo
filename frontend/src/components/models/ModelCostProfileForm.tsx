/**
 * ModelCostProfileForm — the figures that decide what printing this costs.
 *
 * Tier 1 taught the engine to cost purge waste, a failure premium and a
 * four-way labour split. Nothing could enter them, so every item sat at its
 * migration defaults: waste 0, yield 1.0, per-part, the split 0 — which is the
 * superseded model's answer wearing the look of a neutral default. This form
 * is the write path FR-007b requires.
 *
 * Three things it is deliberate about:
 *
 * 1. **A blank field is "not entered", never zero.** A zero purge weight is a
 *    claim that priming a plate consumes nothing; an empty field is the
 *    operator not having weighed it yet, and the breakdown says which (FR-001,
 *    FR-019).
 * 2. **Every figure shows where it came from.** A measured figure past the
 *    tenant's staleness threshold is flagged and still shown, because an
 *    operator with an old number can judge it and one with a blank cannot
 *    (FR-005). An observed figure is read-only: it is refreshed from its
 *    source, not typed over (FR-004).
 * 3. **The failure mode is explained, not just offered.** The same yield
 *    figure means different things under each mode — per-part divides by `y`,
 *    per-plate by `y^N` — so a plate of four parts costs more under per-plate
 *    at the same yield (FR-015a–e). Picking the wrong one is a silent error,
 *    so the consequence is written beside the choice.
 */

import { useEffect } from 'react'
import { useQuery } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { AlertCircle, Loader2, SlidersHorizontal } from 'lucide-react'

import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from '@/components/ui/form'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Separator } from '@/components/ui/separator'
import { ProvenanceBadge } from '@/components/pricing/ProvenanceBadge'
import { useModelCostProfile, useUpdateModelCostProfile } from '@/hooks/usePricing'
import { getActivePrinters } from '@/lib/api/printers'
import type { CostProfileFieldOrigin, ModelCostProfileUpdate } from '@/types/pricing'
import { apiErrorDetail } from '@/lib/apiError'

/** A blank field means "not entered", which is different from zero. */
const optionalDecimal = (message: string) =>
  z
    .string()
    .trim()
    .refine((value) => value === '' || (/^\d*\.?\d+$/.test(value) && Number(value) >= 0), message)

const optionalWhole = (message: string, { min = 0 }: { min?: number } = {}) =>
  z
    .string()
    .trim()
    .refine((value) => value === '' || (/^\d+$/.test(value) && Number(value) >= min), message)

const schema = z.object({
  print_time_minutes: optionalWhole('Enter a whole number of minutes, or leave it blank'),
  prints_per_plate: optionalWhole(
    'Enter how many parts share a plate — at least one, since per-plate work is divided across them',
    { min: 1 },
  ),
  plates_per_run: optionalWhole(
    'Enter how many plates one run takes — at least one; plate setup is charged once per plate',
    { min: 1 },
  ),
  waste_grams: optionalDecimal('Enter a non-negative weight, or leave it blank'),
  expected_yield: z
    .string()
    .trim()
    .refine(
      (value) => value === '' || (/^\d*\.?\d+$/.test(value) && Number(value) > 0 && Number(value) <= 1),
      'Enter a success rate above 0 and up to 1 — 0.92 means 92% of starts reach a sellable part',
    ),
  failure_mode: z.enum(['per_part', 'per_plate']),
  labor_hours_per_plate: optionalDecimal('Enter non-negative hours, or leave it blank'),
  labor_hours_per_item: optionalDecimal('Enter non-negative hours, or leave it blank'),
  finishing_hours_per_item: optionalDecimal('Enter non-negative hours, or leave it blank'),
  packing_hours_per_item: optionalDecimal('Enter non-negative hours, or leave it blank'),
  /** '' is "no machine planned": the policy's default machine rate applies. */
  planned_printer_id: z.string(),
  /** The figures sent are estimates, recorded as assumed rather than measured. */
  are_estimates: z.boolean(),
})

type FormValues = z.infer<typeof schema>

interface ModelCostProfileFormProps {
  modelId: string
  modelName?: string
  /** False for a viewer: they may read every figure but change none (FR-007c). */
  canEdit?: boolean
  /** Called after a successful save, for a dialog that wants to close itself. */
  onSaved?: () => void
}

export function ModelCostProfileForm({
  modelId,
  modelName,
  canEdit = true,
  onSaved,
}: ModelCostProfileFormProps) {
  const { profile, isLoading, error } = useModelCostProfile(modelId)
  const { updateCostProfileAsync, isUpdating, error: saveError } =
    useUpdateModelCostProfile(modelId)

  // The machine an item is planned on prices its machine time (FR-011, T243).
  const { data: printers = [] } = useQuery({
    queryKey: ['printers', 'active'],
    queryFn: getActivePrinters,
  })

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      print_time_minutes: '',
      prints_per_plate: '',
      plates_per_run: '',
      waste_grams: '',
      expected_yield: '',
      failure_mode: 'per_part',
      labor_hours_per_plate: '',
      labor_hours_per_item: '',
      finishing_hours_per_item: '',
      packing_hours_per_item: '',
      planned_printer_id: '',
      are_estimates: false,
    },
  })

  useEffect(() => {
    if (profile && !form.formState.isDirty) {
      form.reset({
        print_time_minutes:
          profile.print_time_minutes === null ? '' : String(profile.print_time_minutes),
        prints_per_plate: String(profile.prints_per_plate),
        plates_per_run: String(profile.plates_per_run ?? 1),
        waste_grams: profile.waste_grams ?? '',
        expected_yield: profile.expected_yield ?? '',
        failure_mode: profile.failure_mode,
        labor_hours_per_plate: profile.labor_hours_per_plate ?? '',
        labor_hours_per_item: profile.labor_hours_per_item ?? '',
        finishing_hours_per_item: profile.finishing_hours_per_item ?? '',
        packing_hours_per_item: profile.packing_hours_per_item ?? '',
        planned_printer_id: profile.planned_printer_id ?? '',
        are_estimates: false,
      })
    }
  }, [profile, form])

  const originOf = (fieldName: string): CostProfileFieldOrigin | undefined =>
    profile?.origins.find((entry) => entry.field_name === fieldName)

  const isReadOnly = (fieldName: string) => {
    if (!canEdit) return true
    const origin = originOf(fieldName)
    // An observed figure is refreshed from its source and never typed over
    // (FR-004). The server refuses it either way; disabling the input is so the
    // operator does not type into a field that cannot accept it.
    return origin ? !origin.editable : false
  }

  const onSubmit = async (values: FormValues) => {
    // Only what the operator filled in is sent. A blank field must not erase a
    // figure recorded earlier, and the mode is always sent because a select
    // always holds one.
    const changes: ModelCostProfileUpdate = { failure_mode: values.failure_mode }
    if (values.print_time_minutes !== '') {
      changes.print_time_minutes = Number(values.print_time_minutes)
    }
    if (values.prints_per_plate !== '') {
      changes.prints_per_plate = Number(values.prints_per_plate)
    }
    // Sent only when changed, so saving another figure does not re-record an
    // untouched plate count as freshly measured.
    if (values.plates_per_run !== '' && form.formState.dirtyFields.plates_per_run) {
      changes.plates_per_run = Number(values.plates_per_run)
    }
    for (const field of [
      'waste_grams',
      'expected_yield',
      'labor_hours_per_plate',
      'labor_hours_per_item',
      'finishing_hours_per_item',
      'packing_hours_per_item',
    ] as const) {
      if (values[field] !== '') changes[field] = values[field]
    }
    // Sent only when changed, and as null to clear: unlike a blank figure, "no
    // machine planned" is a choice the operator can make.
    if (form.formState.dirtyFields.planned_printer_id) {
      changes.planned_printer_id = values.planned_printer_id || null
    }

    // An estimate is never recorded as a measurement (spec 018).
    if (values.are_estimates) {
      const figures = Object.keys(changes).filter(
        (key) => key !== 'failure_mode' && key !== 'planned_printer_id',
      )
      if (figures.length > 0) {
        changes.sources = Object.fromEntries(figures.map((key) => [key, 'assumed' as const]))
      }
    }

    await updateCostProfileAsync(changes)
    form.reset(values)
    onSaved?.()
  }

  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center py-8">
          <Loader2 className="h-6 w-6 animate-spin" />
        </CardContent>
      </Card>
    )
  }

  if (error) {
    return (
      <Alert variant="destructive">
        <AlertCircle className="h-4 w-4" />
        <AlertTitle>Error</AlertTitle>
        <AlertDescription>Failed to load this item&apos;s cost profile</AlertDescription>
      </Alert>
    )
  }

  /** The label, with the origin of the figure beside it. */
  const labelWithOrigin = (text: string, fieldName: string) => {
    const origin = originOf(fieldName)
    return (
      <div className="flex items-center gap-2">
        <span>{text}</span>
        {origin && (
          <ProvenanceBadge
            source={origin.source}
            asOf={origin.as_of}
            isStale={origin.is_stale}
            isDefault={!origin.as_of}
          />
        )}
      </div>
    )
  }

  const incomplete = profile?.incomplete_reasons ?? []

  return (
    <Card data-testid="model-cost-profile-form">
      <CardHeader>
        <div className="flex items-center gap-2">
          <SlidersHorizontal className="h-5 w-5" />
          <CardTitle>Cost profile{modelName ? ` — ${modelName}` : ''}</CardTitle>
        </div>
        <CardDescription>
          The measurements that decide what printing this costs: how long a plate takes, how
          much filament is purged before the part, how often a print fails, and the minutes of
          handling, finishing and packing it takes. These are measurements, so any member can
          record them.
        </CardDescription>
      </CardHeader>

      <CardContent className="space-y-4">
        {incomplete.length > 0 && (
          <Alert data-testid="profile-incomplete">
            <AlertCircle className="h-4 w-4" />
            <AlertTitle>This item is not fully costed yet</AlertTitle>
            <AlertDescription>
              <ul className="list-disc pl-4">
                {incomplete.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            </AlertDescription>
          </Alert>
        )}

        {saveError && (
          <Alert variant="destructive">
            <AlertCircle className="h-4 w-4" />
            <AlertTitle>Not saved</AlertTitle>
            <AlertDescription>{apiErrorDetail(saveError)}</AlertDescription>
          </Alert>
        )}

        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-4">
            <FormField
              control={form.control}
              name="print_time_minutes"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>{labelWithOrigin('Plate print time', 'print_time_minutes')}</FormLabel>
                  <FormControl>
                    <Input
                      inputMode="numeric"
                      placeholder="570"
                      disabled={isReadOnly('print_time_minutes')}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    Minutes for one whole plate, as the slicer reports it — or for the whole run,
                    for an item printed across several plates. Without it the machine and
                    overhead lines cannot be costed at all.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="planned_printer_id"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Planned machine</FormLabel>
                  <FormControl>
                    <select
                      className="flex h-9 w-full rounded-md border border-input bg-transparent px-3 py-1 text-sm shadow-sm"
                      disabled={!canEdit}
                      {...field}
                    >
                      <option value="">No machine planned (default machine rate)</option>
                      {printers.map((printer) => (
                        <option key={printer.id} value={printer.id}>
                          {printer.name}
                        </option>
                      ))}
                      {profile?.planned_printer_id &&
                        !printers.some((printer) => printer.id === profile.planned_printer_id) && (
                          <option value={profile.planned_printer_id}>
                            {profile.planned_printer_name ?? 'Inactive machine'}
                          </option>
                        )}
                    </select>
                  </FormControl>
                  <FormDescription>
                    The printer this item normally runs on. Its own depreciation, maintenance and
                    power give the machine-time cost; without one, the default rate in your
                    pricing policy applies. A queued job assigned to another printer is costed on
                    that printer instead.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="prints_per_plate"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>{labelWithOrigin('Parts per plate', 'prints_per_plate')}</FormLabel>
                  <FormControl>
                    <Input
                      inputMode="numeric"
                      placeholder="1"
                      disabled={isReadOnly('prints_per_plate')}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    How many of this part one plate carries. Plate time, purge and plate
                    preparation are all divided across it.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="waste_grams"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>{labelWithOrigin('Purge and priming (g)', 'waste_grams')}</FormLabel>
                  <FormControl>
                    <Input
                      inputMode="decimal"
                      placeholder="3.00"
                      disabled={isReadOnly('waste_grams')}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    Filament consumed per plate that never ends up in a part — purge, priming and
                    colour changes. Costed as its own line, not folded into the part weight.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <Separator />

            <FormField
              control={form.control}
              name="expected_yield"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>{labelWithOrigin('Success rate', 'expected_yield')}</FormLabel>
                  <FormControl>
                    <Input
                      inputMode="decimal"
                      placeholder="0.92"
                      disabled={isReadOnly('expected_yield')}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    The share of starts that reach a sellable part, as a fraction: 0.92 is 92%.
                    It raises the cost of the work exposed to failure and leaves packaging and
                    packing alone — those happen on a part already known good.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="failure_mode"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>How failures happen</FormLabel>
                  <Select
                    onValueChange={field.onChange}
                    value={field.value}
                    disabled={!canEdit}
                  >
                    <FormControl>
                      <SelectTrigger data-testid="failure-mode-select">
                        <SelectValue />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      <SelectItem value="per_part">
                        Parts fail on their own (per part)
                      </SelectItem>
                      <SelectItem value="per_plate">
                        One failure ruins the plate (per plate)
                      </SelectItem>
                    </SelectContent>
                  </Select>
                  <FormDescription>
                    The same success rate means different things here. With parts failing on
                    their own, one bad part costs you one part. With a plate at stake, a single
                    failure costs the whole plate — so a plate of four is markedly dearer at the
                    same success rate. Changing this stops your recorded success rate counting
                    as evidence for the new mode, because it was never measured under it.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <Separator />

            <FormField
              control={form.control}
              name="labor_hours_per_plate"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>
                    {labelWithOrigin('Setup per plate (hours)', 'labor_hours_per_plate')}
                  </FormLabel>
                  <FormControl>
                    <Input
                      inputMode="decimal"
                      placeholder="0.250"
                      disabled={isReadOnly('labor_hours_per_plate')}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    Work each plate needs once however many parts are on it — loading, starting,
                    clearing the bed, swapping filament. Charged once for every plate of a run,
                    then divided across the plate&apos;s output.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="plates_per_run"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>{labelWithOrigin('Plates per run', 'plates_per_run')}</FormLabel>
                  <FormControl>
                    <Input
                      inputMode="numeric"
                      placeholder="1"
                      disabled={isReadOnly('plates_per_run')}
                      data-testid="plates-per-run"
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    How many plates one run of this item takes — 28 for an item printed in 28
                    plates. Setup per plate is charged that many times. Print time and filament
                    above stay the whole run&apos;s totals and are not multiplied.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="labor_hours_per_item"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>
                    {labelWithOrigin(
                      'Handling and assembly per item (hours)',
                      'labor_hours_per_item',
                    )}
                  </FormLabel>
                  <FormControl>
                    <Input
                      inputMode="decimal"
                      placeholder="0.050"
                      disabled={isReadOnly('labor_hours_per_item')}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    Work every finished item needs on its own — taking parts off the plate and
                    assembling a multi-part item. Never divided across a plate or multiplied by
                    the plate count.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="finishing_hours_per_item"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>
                    {labelWithOrigin('Finishing per item (hours)', 'finishing_hours_per_item')}
                  </FormLabel>
                  <FormControl>
                    <Input
                      inputMode="decimal"
                      placeholder="0.100"
                      disabled={isReadOnly('finishing_hours_per_item')}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    Sanding, supports, painting, careful assembly. Charged at your finishing rate,
                    which can differ from the handling rate.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="packing_hours_per_item"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>
                    {labelWithOrigin('Packing per item (hours)', 'packing_hours_per_item')}
                  </FormLabel>
                  <FormControl>
                    <Input
                      inputMode="decimal"
                      placeholder="0.083"
                      disabled={isReadOnly('packing_hours_per_item')}
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    Boxing a finished part. Never raised by the failure rate — a part being
                    packed has already succeeded.
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

            {canEdit && (
              <FormField
                control={form.control}
                name="are_estimates"
                render={({ field }) => (
                  <FormItem>
                    <div className="flex items-center gap-2">
                      <FormControl>
                        <input
                          type="checkbox"
                          className="h-4 w-4"
                          checked={field.value}
                          onChange={(event) => field.onChange(event.target.checked)}
                          data-testid="are-estimates"
                        />
                      </FormControl>
                      <FormLabel className="!mt-0">These figures are estimates</FormLabel>
                    </div>
                    <FormDescription>
                      Tick when you have not timed or weighed them yet. They are then recorded as
                      assumed, not measured, and the cost says how much of it is a guess.
                    </FormDescription>
                  </FormItem>
                )}
              />
            )}

            {canEdit && (
              <Button type="submit" disabled={isUpdating}>
                {isUpdating && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
                Save cost profile
              </Button>
            )}
          </form>
        </Form>
      </CardContent>
    </Card>
  )
}
