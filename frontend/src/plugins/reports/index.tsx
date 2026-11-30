import { useState } from "react";
import { downloadAuthenticatedFile } from "../../auth/keycloak";
import { generateReport, PluginApiError, type GeneratedReport } from "./api";
import "./styles.css";

export interface ReportGenerationPluginProps {
  researchId: string | null;
  runId?: string | null;
}

export default function ReportGenerationPlugin({ researchId, runId = null }: ReportGenerationPluginProps) {
  const [result, setResult] = useState<GeneratedReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  async function handleGenerate() {
    if (!runId) return;
    setBusy(true);
    setError(null);
    setUnavailable(false);
    try {
      setResult(await generateReport(runId));
    } catch (reason) {
      setResult(null);
      setError(reason instanceof Error ? reason.message : "Report generation failed.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="science-plugin science-plugin-reports" data-research-id={researchId ?? ""}>
      <header className="science-plugin__header">
        <div>
          <p className="science-plugin__eyebrow">REPORT GENERATION · ARTIFACT WORKSPACE</p>
          <h2>Generate a reproducible report</h2>
          <p className="science-plugin__lede">
            Create a Markdown synthesis from the persisted plan, evidence, sources, run events and artifact manifest.
          </p>
        </div>
        <span className="science-plugin__source">Template report</span>
      </header>

      {!runId ? (
        <div className="science-plugin__empty">
          <strong>Select a research run</strong>
          <span>The host must supply the active run ID. Reports are generated for a run, not from a free-form chat prompt.</span>
        </div>
      ) : (
        <div className="science-plugin__run-row">
          <div><small>ACTIVE RESEARCH RUN</small><code>{runId}</code></div>
          <button type="button" disabled={busy} onClick={() => void handleGenerate()}>
            {busy ? "Generating…" : result ? "Regenerate report" : "Generate report"}
          </button>
        </div>
      )}

      {busy && <p className="science-plugin__muted" role="status">Generating the report from persisted records…</p>}
      {error && <div className={unavailable ? "science-plugin__notice" : "science-plugin__error"} role="alert"><strong>{unavailable ? "Report service unavailable" : "Report generation failed"}</strong><span>{error}</span></div>}

      {result && (
        <>
          <div className="science-plugin__summary">
            <div><strong>{result.included_evidence_count}</strong><span>evidence records</span></div>
            <div><strong>{result.included_artifact_count}</strong><span>existing artifacts</span></div>
            <div><strong>{result.artifact.size_bytes.toLocaleString()}</strong><span>report bytes</span></div>
          </div>
          <div className="science-plugin__artifact">
            <div>
              <strong>{result.artifact.name}</strong>
              <small>Artifact ID: {result.artifact.artifact_id}</small>
              <small>SHA-256: {result.artifact.sha256}</small>
              <small>Created: {new Date(result.artifact.created_at).toLocaleString()}</small>
            </div>
            <button
              type="button"
              onClick={() => void downloadAuthenticatedFile(
                `/api/v1/research/runs/${encodeURIComponent(result.artifact.run_id)}/artifacts/${encodeURIComponent(result.artifact.artifact_id)}/download`,
                result.artifact.name,
              ).catch((reason: unknown) => {
                setError(reason instanceof Error ? reason.message : "Artifact download failed.");
              })}
            >
              Download Markdown
            </button>
          </div>
          <div className="science-plugin__preview-heading"><strong>Markdown report preview</strong><span>Generated from saved records</span></div>
          <pre className="science-plugin__preview">{result.report}</pre>
        </>
      )}

      <footer className="science-plugin__footnote">
        This is a traceable template synthesis, not a peer-reviewed manuscript or independent validation. It cannot add experimental results that are absent from the persisted records.
      </footer>
    </section>
  );
}
