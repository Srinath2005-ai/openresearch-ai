export interface ReportArtifact {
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

export interface GeneratedReport {
  report: string;
  artifact: ReportArtifact;
  included_evidence_count: number;
  included_artifact_count: number;
}

export class PluginApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "PluginApiError";
  }
}

async function requestJson<T>(path: string, fallbackPath?: string): Promise<T> {
  let response = await fetch(path, {
    method: path.includes("/generate") ? "POST" : "GET",
    credentials: "same-origin",
  });
  if (response.status === 404 && fallbackPath) {
    response = await fetch(fallbackPath, { method: "POST", credentials: "same-origin" });
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload: unknown = await response.json();
      if (payload && typeof payload === "object" && "detail" in payload) {
        message = String(payload.detail);
      }
    } catch {
      // Keep status-based message.
    }
    throw new PluginApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export function generateReport(runId: string): Promise<GeneratedReport> {
  const id = encodeURIComponent(runId);
  return requestJson(
    `/api/v1/plugins/openresearch.report_generation/runs/${id}/generate`,
    `/api/v1/research/runs/${id}/report`,
  );
}

export function artifactDownloadUrl(runId: string, artifactId: string): string {
  return `/api/v1/research/runs/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(artifactId)}/download`;
}
