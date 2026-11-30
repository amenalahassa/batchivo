/**
 * Model API client
 *
 * Provides TypeScript functions for interacting with the models API endpoints.
 * Models are printed items with BOM (Bill of Materials).
 */

import { apiClient } from '../api'
import { config } from '../config'
import { getAuthTokens } from '../auth'
import { detailText } from '../apiError'
import type { Dimensions, FileMeasurement } from '@/types/packaging'

/** Bearer header for the raw `fetch()` calls below (multipart uploads the
 * shared axios client doesn't carry), reading the same token store the
 * axios client uses - NOT the plain 'access_token' localStorage key (that
 * key is never written anywhere; tokens are stored as a JSON blob under
 * 'batchivo_auth_tokens' via auth.ts), which silently sent `Bearer null`. */
function authHeader(): Record<string, string> {
  const token = getAuthTokens()?.accessToken
  return token ? { Authorization: `Bearer ${token}` } : {}
}

/**
 * Extract a human-readable message from a failed fetch Response.
 *
 * FastAPI's `detail` is usually a string, but on a 422 validation error it's
 * an array of {msg, loc, ...} objects - passing that straight to `new
 * Error()` stringifies to "[object Object]". Also guards against a
 * non-JSON error body (e.g. an HTML page from a proxy/gateway in front of
 * a down backend), which would otherwise throw out of `response.json()`
 * and mask the real HTTP status.
 */
async function extractErrorMessage(response: Response, fallback: string): Promise<string> {
  let body: unknown
  try {
    body = await response.json()
  } catch {
    return `${fallback} (server returned ${response.status} ${response.statusText || ''}`.trim() + ')'
  }

  const text = detailText((body as { detail?: unknown } | null)?.detail)
  return text ?? `${fallback} (server returned ${response.status})`
}

// ==================== Types ====================

export interface CostBreakdown {
  material_cost: string
  component_cost: string
  labor_cost: string
  overhead_cost: string
  total_cost: string
}

export interface ModelMaterial {
  id: string
  /** Null for a line costed from a filament type's catalogue price (spec 017). */
  spool_id: string | null
  /** The filament type a spool-less line names, if any. */
  filament_type_id?: string | null
  catalogue_variant?: string | null
  filament_type?: {
    id: string
    brand: string
    color: string
    color_hex?: string | null
    material_type_code?: string | null
  } | null
  /** What the line is costed from: override, spool or catalogue. */
  basis?: 'override' | 'spool' | 'catalogue' | null
  weight_grams: string
  /** The operator's override; null costs the line from the spool. */
  cost_per_gram: string | null
  /** What the line is costed at: the override, else the spool's landed figure. */
  resolved_cost_per_gram: string | null
  /** Weight times the resolved per-gram figure, as the server computed it. */
  line_cost: string | null
  created_at: string
  updated_at: string
}

export interface ModelComponent {
  id: string
  component_name: string
  quantity: number
  unit_cost: string
  supplier?: string
  notes?: string
  created_at: string
  updated_at: string
}

// File types for 3D model files
export type ModelFileType = 'source_stl' | 'source_3mf' | 'slicer_project' | 'gcode' | 'plate_layout'

// Where the file is stored
export type FileLocation = 'uploaded' | 'local_reference'

// Result of parsing a .3mf file's embedded slicer metadata (transient, not persisted)
export interface ThreeMFFilamentUse {
  /** Slicer filament number (1-based); maps the filament to an AMS slot (spec 011). */
  id?: number | null
  type: string | null
  color: string | null
  grams: number | null
}

export interface ThreeMFPlateInfo {
  index: number
  print_time_minutes: number | null
  filament_weight_grams: number | null
  /** Objects the plate prints (skipped ones excluded); null when the file does not list them. */
  object_count?: number | null
  filaments?: ThreeMFFilamentUse[]
}

export interface ThreeMFParseResponse {
  print_time_minutes: number | null
  filament_weight_grams: number | null
  plate_count: number | null
  source_plate_index: number | null
  slicer_detected: 'bambu_orca' | 'prusaslicer' | null
  thumbnail_available: boolean
  /** Per-plate breakdown (Bambu/Orca only; empty for PrusaSlicer or single-plate files). */
  plates: ThreeMFPlateInfo[]
  /** The build's bounding box, measured but not stored (packaging advisor). */
  measurement?: FileMeasurement | null
}

export interface ModelFile {
  id: string
  model_id: string
  file_type: ModelFileType
  file_location: FileLocation
  file_url?: string
  local_path?: string
  local_path_exists?: boolean
  original_filename: string
  file_size?: number
  content_type?: string
  part_name?: string
  version?: string
  is_primary: boolean
  notes?: string
  uploaded_at: string
  uploaded_by_user_id?: string
  created_at: string
  updated_at: string
  /** Bounding box measured from the file; null for G-code (packaging advisor). */
  measurement?: FileMeasurement | null
  /** The version the file belongs to (spec 004). */
  version_id?: string | null
  /** A sliced plate (G-code or .gcode.3mf): it holds the print, not the part's shape. */
  is_sliced?: boolean
}

/** What an upload returns: the file, and whether a new version was made for it (FR-009a). */
export interface ModelFileUploadResult {
  file: ModelFile
  measurement?: FileMeasurement | null
  version_created: boolean
}

/** Where an uploaded file goes: an existing version, or a new one. */
export interface UploadVersionTarget {
  versionId?: string
  newVersionLabel?: string
  newVersionNote?: string
}

/**
 * The file type a file's name implies (T020). A `.gcode.3mf` is a sliced plate,
 * so it is G-code even though it ends in `.3mf`.
 */
export function inferModelFileType(filename: string): ModelFileType | null {
  const name = filename.toLowerCase()
  if (name.endsWith('.gcode.3mf') || /\.(gcode|gco|g|bgcode)$/.test(name)) return 'gcode'
  if (name.endsWith('.stl')) return 'source_stl'
  if (name.endsWith('.3mf')) return 'source_3mf'
  return null
}

export interface LocalPathValidationResponse {
  path: string
  exists: boolean
  is_file: boolean
  file_size?: number
  filename?: string
}

export interface ModelFileListResponse {
  files: ModelFile[]
  total: number
}

export interface Model {
  id: string
  tenant_id: string
  sku: string
  name: string
  description?: string
  category?: string
  image_url?: string
  labor_hours: string
  labor_rate_override?: string
  overhead_percentage: string
  is_active: boolean
  // Metadata fields
  designer?: string
  source?: string
  print_time_minutes?: number
  prints_per_plate: number
  machine?: string
  last_printed_date?: string
  units_in_stock: number
  created_at: string
  updated_at: string
  // Computed cost (from list endpoint)
  total_cost?: string
  /**
   * What the engine could not cost. Non-empty means `total_cost` is a floor
   * rather than a cost, and the row must say so (FR-019).
   */
  incomplete_reasons?: string[]
  // Production cost tracking (Phase 2)
  actual_production_cost?: string
  production_cost_count: number
  production_cost_updated_at?: string
  /** Length × width × height with where they came from (packaging advisor, FR-001). */
  dimensions?: Dimensions | null
  /** Spec 007: the idea this was made from, if any. */
  source_idea_id?: string | null
  source_idea_title?: string | null
  source_idea_archived?: boolean | null
}

export interface ModelDetail extends Model {
  materials: ModelMaterial[]
  components: ModelComponent[]
  cost_breakdown: CostBreakdown
  files?: ModelFile[]
}

export interface ModelListResponse {
  models: Model[]
  total: number
  skip: number
  limit: number
}

export interface ModelCreateRequest {
  sku: string
  name: string
  description?: string
  category?: string
  image_url?: string
  labor_hours?: string
  labor_rate_override?: string
  overhead_percentage?: string
  designer?: string
  source?: string
  print_time_minutes?: number
  prints_per_plate?: number
  machine?: string
  units_in_stock?: number
}

export interface ModelUpdateRequest {
  sku?: string
  name?: string
  description?: string
  category?: string
  image_url?: string
  labor_hours?: string
  labor_rate_override?: string
  overhead_percentage?: string
  is_active?: boolean
  designer?: string
  source?: string
  print_time_minutes?: number
  prints_per_plate?: number
  machine?: string
  last_printed_date?: string
  units_in_stock?: number
}

export interface ModelMaterialCreateRequest {
  spool_id: string
  weight_grams: string
  /** Omit to cost the line at the spool's landed per-gram figure (T254). */
  cost_per_gram?: string
}

export interface ModelComponentCreateRequest {
  component_name: string
  quantity: number
  unit_cost: string
  supplier?: string
  notes?: string
}

export interface ModelListParams {
  skip?: number
  limit?: number
  search?: string
  category?: string
  is_active?: boolean
}

// Production Defaults (for auto-populating production runs)
export interface BOMSpoolSuggestion {
  spool_id: string
  spool_name: string
  material_type_code: string
  color: string
  color_hex?: string
  /** Grams on the bill of materials: one whole plate run. */
  weight_grams: string
  /** Grams one item takes from this line, as the cost reads them (per-printer weight or bill ÷ items per plate), by the server. */
  weight_grams_per_item: string
  cost_per_gram: string | null
  current_weight: string
  is_active: boolean
}

export interface ModelProductionDefaults {
  model_id: string
  sku: string
  name: string
  machine?: string
  print_time_minutes?: number
  prints_per_plate: number
  /** Print minutes one item takes on the planned printer, as the cost reads them; null when no time is recorded. */
  print_minutes_per_item?: string | null
  bom_materials: BOMSpoolSuggestion[]
}

// ==================== API Functions ====================

/**
 * List all models with pagination and filtering
 */
export async function listModels(params?: ModelListParams): Promise<ModelListResponse> {
  const queryParams = new URLSearchParams()

  if (params?.skip !== undefined) queryParams.append('skip', params.skip.toString())
  if (params?.limit !== undefined) queryParams.append('limit', params.limit.toString())
  if (params?.search) queryParams.append('search', params.search)
  if (params?.category) queryParams.append('category', params.category)
  if (params?.is_active !== undefined) queryParams.append('is_active', params.is_active.toString())

  const url = `/api/v1/models${queryParams.toString() ? `?${queryParams.toString()}` : ''}`
  return apiClient.get<ModelListResponse>(url)
}

/**
 * Get a single model by ID with full details (materials, components, cost breakdown)
 */
export async function getModel(modelId: string): Promise<ModelDetail> {
  return apiClient.get<ModelDetail>(`/api/v1/models/${modelId}`)
}

/**
 * Get production defaults for a model (BOM materials with inventory, printer, print time)
 *
 * Used to auto-populate production run creation wizard with suggested materials and settings.
 * Returns model defaults including BOM materials with current spool inventory.
 */
export async function getModelProductionDefaults(modelId: string): Promise<ModelProductionDefaults> {
  return apiClient.get<ModelProductionDefaults>(`/api/v1/models/${modelId}/production-defaults`)
}

/**
 * Create a new model
 */
export async function createModel(data: ModelCreateRequest): Promise<ModelDetail> {
  return apiClient.post<ModelDetail>('/api/v1/models', data)
}

/**
 * Update an existing model
 */
export async function updateModel(modelId: string, data: ModelUpdateRequest): Promise<ModelDetail> {
  return apiClient.put<ModelDetail>(`/api/v1/models/${modelId}`, data)
}

/**
 * Delete a model (soft delete - sets is_active=false)
 */
export async function deleteModel(modelId: string): Promise<void> {
  return apiClient.delete(`/api/v1/models/${modelId}`)
}

// ==================== BOM (Materials) Operations ====================

/**
 * Add a material to model's Bill of Materials
 */
export async function addModelMaterial(
  modelId: string,
  data: ModelMaterialCreateRequest
): Promise<ModelMaterial> {
  return apiClient.post<ModelMaterial>(`/api/v1/models/${modelId}/materials`, data)
}

/**
 * Remove a material from model's BOM
 */
export async function removeModelMaterial(modelId: string, materialId: string): Promise<void> {
  return apiClient.delete(`/api/v1/models/${modelId}/materials/${materialId}`)
}

// ==================== Component Operations ====================

/**
 * Add a component to model (magnets, inserts, etc.)
 */
export async function addModelComponent(
  modelId: string,
  data: ModelComponentCreateRequest
): Promise<ModelComponent> {
  return apiClient.post<ModelComponent>(`/api/v1/models/${modelId}/components`, data)
}

/**
 * Remove a component from model
 */
export async function removeModelComponent(modelId: string, componentId: string): Promise<void> {
  return apiClient.delete(`/api/v1/models/${modelId}/components/${componentId}`)
}

// ==================== Import/Export Operations ====================

export interface ImportModelsResponse {
  success: boolean
  created: number
  updated: number
  skipped: number
  total_rows: number
  errors?: string[]
}

/**
 * Import models from CSV file
 */
export async function importModels(file: File): Promise<ImportModelsResponse> {
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(`${config.apiBaseUrl}/api/v1/models/import`, {
    method: 'POST',
    headers: authHeader(),
    body: formData,
  })

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response, 'Import failed'))
  }

  return response.json()
}

/**
 * Export all models to CSV file
 */
export async function exportModels(): Promise<Blob> {
  const response = await fetch(`${config.apiBaseUrl}/api/v1/models/export`, {
    method: 'GET',
    headers: authHeader(),
  })

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response, 'Export failed'))
  }

  return response.blob()
}

// ==================== Model File Operations ====================

/**
 * Get all files for a model
 */
export async function getModelFiles(modelId: string): Promise<ModelFile[]> {
  const response = await apiClient.get<ModelFileListResponse>(`/api/v1/models/${modelId}/files`)
  return response.files
}

/**
 * Upload a file for a model.
 *
 * Without a version target the file joins the active version, as before
 * (no breaking change); `newVersionLabel` makes a new, inactive version for it.
 * Returns the whole upload result so the caller can offer "Make active".
 */
export async function uploadModelFileWithResult(
  modelId: string,
  file: File,
  fileType?: ModelFileType,
  options?: {
    partName?: string
    version?: string
    isPrimary?: boolean
    notes?: string
  } & UploadVersionTarget
): Promise<ModelFileUploadResult> {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('file_type', fileType ?? inferModelFileType(file.name) ?? 'source_3mf')
  if (options?.partName) formData.append('part_name', options.partName)
  if (options?.version) formData.append('version', options.version)
  if (options?.isPrimary) formData.append('is_primary', 'true')
  if (options?.notes) formData.append('notes', options.notes)
  if (options?.versionId) formData.append('version_id', options.versionId)
  if (options?.newVersionLabel) formData.append('new_version_label', options.newVersionLabel)
  if (options?.newVersionNote) formData.append('new_version_note', options.newVersionNote)

  let response: Response
  try {
    response = await fetch(`${config.apiBaseUrl}/api/v1/models/${modelId}/files`, {
      method: 'POST',
      headers: authHeader(),
      body: formData,
    })
  } catch {
    throw new Error("Couldn't reach the server to upload this file. Check your connection and try again.")
  }

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response, 'Upload failed'))
  }

  const result = await response.json()
  return { ...result, version_created: Boolean(result.version_created) }
}

/**
 * Upload a file for a model; resolves to the stored file.
 */
export async function uploadModelFile(
  modelId: string,
  file: File,
  fileType?: ModelFileType,
  options?: {
    partName?: string
    version?: string
    isPrimary?: boolean
    notes?: string
  } & UploadVersionTarget
): Promise<ModelFile> {
  return (await uploadModelFileWithResult(modelId, file, fileType, options)).file
}

/**
 * Parse a .3mf file's embedded slicer metadata (print time, filament weight,
 * plate count) without attaching it to any model. Used to pre-fill the model
 * creation form before a model exists.
 */
export async function parse3mfFile(file: File): Promise<ThreeMFParseResponse> {
  const formData = new FormData()
  formData.append('file', file)

  let response: Response
  try {
    response = await fetch(`${config.apiBaseUrl}/api/v1/models/files/parse-3mf`, {
      method: 'POST',
      headers: authHeader(),
      body: formData,
    })
  } catch {
    throw new Error("Couldn't reach the server to parse this file. Check your connection and try again.")
  }

  if (!response.ok) {
    throw new Error(await extractErrorMessage(response, 'Failed to parse 3MF file'))
  }

  return response.json()
}

/**
 * Update file metadata
 */
export async function updateModelFile(
  modelId: string,
  fileId: string,
  data: {
    part_name?: string
    version?: string
    is_primary?: boolean
    notes?: string
  }
): Promise<ModelFile> {
  return apiClient.patch(`/api/v1/models/${modelId}/files/${fileId}`, data)
}

/**
 * Delete a model file
 */
export async function deleteModelFile(modelId: string, fileId: string): Promise<void> {
  return apiClient.delete(`/api/v1/models/${modelId}/files/${fileId}`)
}

/**
 * Get download URL for a file
 */
export function getModelFileDownloadUrl(modelId: string, fileId: string): string {
  return `${config.apiBaseUrl}/api/v1/models/${modelId}/files/${fileId}/download`
}

/**
 * Link a local file to a model (no upload, just store path reference)
 */
export async function linkLocalModelFile(
  modelId: string,
  localPath: string,
  fileType: ModelFileType,
  options?: {
    partName?: string
    version?: string
    isPrimary?: boolean
    notes?: string
  } & UploadVersionTarget
): Promise<ModelFile> {
  const response = await apiClient.post<{ file: ModelFile; message: string }>(
    `/api/v1/models/${modelId}/files/link-local`,
    {
      local_path: localPath,
      file_type: fileType,
      part_name: options?.partName,
      version: options?.version,
      is_primary: options?.isPrimary ?? false,
      notes: options?.notes,
      version_id: options?.versionId,
      new_version_label: options?.newVersionLabel,
      new_version_note: options?.newVersionNote,
    }
  )
  return response.file
}

/**
 * Validate a local file path
 */
export async function validateLocalPath(path: string): Promise<LocalPathValidationResponse> {
  return apiClient.post<LocalPathValidationResponse>('/api/v1/models/validate-local-path', {
    path,
  })
}
