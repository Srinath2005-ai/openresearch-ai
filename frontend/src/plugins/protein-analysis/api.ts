export interface ProteinRecord {
  accession: string;
  protein_name: string;
  gene_symbol: string | null;
  organism: string;
  sequence_length: number;
  sequence: string;
  uniprot_url: string;
}

export interface StructurePrediction {
  accession: string;
  model_id: string;
  model_version: number | null;
  pdb_url: string | null;
  mmcif_url: string | null;
  pae_url: string | null;
  confidence_summary: string;
}

export interface ArtifactRecord {
  artifact_id: string;
  name: string;
  kind: string;
  size_bytes: number;
  sha256: string;
  provenance: Record<string, unknown>;
}

export interface StructureDownloadResult {
  prediction: StructurePrediction;
  download: {
    accession: string;
    model_id: string;
    sha256: string;
    size_bytes: number;
    source_url: string;
  };
  artifact: ArtifactRecord;
}

export class PluginApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "PluginApiError";
  }
}

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  fallbackPath?: string,
): Promise<T> {
  let response = await fetch(path, { ...options, credentials: "same-origin" });
  if (response.status === 404 && fallbackPath) {
    response = await fetch(fallbackPath, { ...options, credentials: "same-origin" });
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload: unknown = await response.json();
      if (payload && typeof payload === "object" && "detail" in payload) {
        message = String(payload.detail);
      }
    } catch {
      // Keep status-based messaging for non-JSON responses.
    }
    throw new PluginApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export function searchUniProt(geneSymbol: string, organismId = 9606, limit = 10): Promise<ProteinRecord[]> {
  const params = new URLSearchParams({
    gene_symbol: geneSymbol,
    organism_id: String(organismId),
    limit: String(limit),
  });
  return requestJson(
    `/api/v1/plugins/openresearch.protein_analysis/uniprot/search?${params}`,
    {},
    `/api/v1/proteins/uniprot/search?${params}`,
  );
}

export function getUniProtRecord(accession: string): Promise<ProteinRecord> {
  const id = encodeURIComponent(accession);
  return requestJson(
    `/api/v1/plugins/openresearch.protein_analysis/uniprot/${id}`,
    {},
    `/api/v1/proteins/uniprot/${id}`,
  );
}

export function getAlphaFoldPrediction(accession: string): Promise<StructurePrediction> {
  const id = encodeURIComponent(accession);
  return requestJson(
    `/api/v1/plugins/openresearch.protein_analysis/uniprot/${id}/alphafold`,
    {},
    `/api/v1/proteins/uniprot/${id}/alphafold`,
  );
}

export function downloadAlphaFoldStructure(
  runId: string,
  stepId: string,
  accession: string,
  format: "pdb" | "cif" = "cif",
): Promise<StructureDownloadResult> {
  const params = new URLSearchParams({ format });
  const path = `/api/v1/research/runs/${encodeURIComponent(runId)}/steps/${encodeURIComponent(stepId)}/proteins/${encodeURIComponent(accession)}/alphafold/download?${params}`;
  return requestJson(path, { method: "POST" });
}
