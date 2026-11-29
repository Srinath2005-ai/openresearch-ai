export interface GeoDataset {
  accession: string;
  title: string;
  summary: string | null;
  organism: string | null;
  sample_count: number | null;
  publication_date: string | null;
  platform_ids: string[];
  record_url: string;
  series_matrix_url: string;
}

export interface GeoSearchResponse {
  query: string;
  total_results: number;
  results: GeoDataset[];
}

export interface ArtifactRecord {
  artifact_id: string;
  run_id: string;
  step_id: string | null;
  kind: string;
  name: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  provenance: Record<string, unknown>;
  created_at: string;
}

export interface GeoDownloadResult {
  dataset: { accession: string; sha256: string; retrieved_at: string; size_bytes: number };
  artifact: ArtifactRecord;
}

export interface GeoInspectionResult {
  inspection: {
    accession: string;
    sample_count: number;
    sample_accessions: string[];
    gene_rows: number;
    may_be_integer_like: boolean;
    raw_count_status: string;
    warnings: string[];
  };
  inspection_artifact: ArtifactRecord;
}

export interface AnalysisResult {
  analysis: {
    method: string;
    condition_column?: string;
    tested_level?: string;
    reference_level?: string;
    sample_count?: number;
    gene_count_tested?: number;
    significant_gene_count?: number;
    input_gene_count?: number;
    enriched_term_count?: number;
    limitations: string[];
  };
  artifacts?: Record<string, ArtifactRecord | null>;
  result_artifact?: ArtifactRecord;
}

export class PluginApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "PluginApiError";
  }
}

async function errorFrom(response: Response): Promise<PluginApiError> {
  let message = `Request failed (${response.status})`;
  try {
    const payload: unknown = await response.json();
    if (payload && typeof payload === "object" && "detail" in payload) {
      message = String(payload.detail);
    }
  } catch {
    // Keep a useful status message for non-JSON responses.
  }
  return new PluginApiError(message, response.status);
}

async function getJson<T>(path: string, fallbackPath?: string): Promise<T> {
  let response = await fetch(path, { credentials: "same-origin" });
  if (response.status === 404 && fallbackPath) {
    response = await fetch(fallbackPath, { credentials: "same-origin" });
  }
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as T;
}

async function postJson<T>(path: string, payload: unknown): Promise<T> {
  const response = await fetch(path, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as T;
}

export function searchGeo(query: string, limit = 20): Promise<GeoSearchResponse> {
  const params = new URLSearchParams({ query, limit: String(limit) });
  return getJson(
    `/api/v1/plugins/openresearch.transcriptomics/geo/search?${params}`,
    `/api/v1/datasets/geo/search?${params}`,
  );
}

export function downloadGeoSeriesMatrix(
  runId: string,
  stepId: string,
  accession: string,
): Promise<GeoDownloadResult> {
  return postJson(
    `/api/v1/research/runs/${encodeURIComponent(runId)}/steps/${encodeURIComponent(stepId)}/datasets/geo/${encodeURIComponent(accession)}/download`,
    {},
  );
}

export function inspectGeoArtifact(
  runId: string,
  artifactId: string,
): Promise<GeoInspectionResult> {
  return postJson(
    `/api/v1/research/runs/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(artifactId)}/inspect-geo-series-matrix`,
    {},
  );
}

export async function runDifferentialExpression(
  runId: string,
  stepId: string,
  input: {
    countsFile: File;
    metadataFile: File;
    conditionColumn: string;
    testedLevel: string;
    referenceLevel: string;
    alpha: number;
    nCpus: number;
  },
): Promise<AnalysisResult> {
  const form = new FormData();
  form.append("counts_file", input.countsFile);
  form.append("metadata_file", input.metadataFile);
  form.append("condition_column", input.conditionColumn);
  form.append("tested_level", input.testedLevel);
  form.append("reference_level", input.referenceLevel);
  form.append("alpha", String(input.alpha));
  form.append("n_cpus", String(input.nCpus));
  const response = await fetch(
    `/api/v1/research/runs/${encodeURIComponent(runId)}/steps/${encodeURIComponent(stepId)}/analysis/differential-expression`,
    { method: "POST", credentials: "same-origin", body: form },
  );
  if (!response.ok) throw await errorFrom(response);
  return (await response.json()) as AnalysisResult;
}

export function runPathwayEnrichment(
  runId: string,
  stepId: string,
  input: {
    genes: string[];
    gene_set_library: string;
    external_service_approved: boolean;
    cutoff: number;
  },
): Promise<AnalysisResult> {
  return postJson(
    `/api/v1/research/runs/${encodeURIComponent(runId)}/steps/${encodeURIComponent(stepId)}/analysis/pathways`,
    input,
  );
}
