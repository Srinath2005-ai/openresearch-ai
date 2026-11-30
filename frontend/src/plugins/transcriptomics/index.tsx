import { useState, type FormEvent } from "react";
import {
  downloadGeoSeriesMatrix,
  inspectGeoArtifact,
  PluginApiError,
  runDifferentialExpression,
  runPathwayEnrichment,
  searchGeo,
  type AnalysisResult,
  type GeoDataset,
  type GeoInspectionResult,
  type GeoSearchResponse,
} from "./api";
import "./styles.css";

export interface TranscriptomicsPluginProps {
  researchId: string | null;
  runId?: string | null;
  geoDownloadStepId?: string | null;
  differentialExpressionStepId?: string | null;
  pathwayEnrichmentStepId?: string | null;
}

export default function TranscriptomicsPlugin({
  researchId,
  runId = null,
  geoDownloadStepId = null,
  differentialExpressionStepId = null,
  pathwayEnrichmentStepId = null,
}: TranscriptomicsPluginProps) {
  const [query, setQuery] = useState("");
  const [searchResults, setSearchResults] = useState<GeoSearchResponse | null>(null);
  const [selected, setSelected] = useState<GeoDataset | null>(null);
  const [downloadArtifactId, setDownloadArtifactId] = useState<string | null>(null);
  const [inspection, setInspection] = useState<GeoInspectionResult | null>(null);
  const [countsFile, setCountsFile] = useState<File | null>(null);
  const [metadataFile, setMetadataFile] = useState<File | null>(null);
  const [conditionColumn, setConditionColumn] = useState("condition");
  const [testedLevel, setTestedLevel] = useState("case");
  const [referenceLevel, setReferenceLevel] = useState("control");
  const [alpha, setAlpha] = useState("0.05");
  const [genesText, setGenesText] = useState("");
  const [geneSetLibrary, setGeneSetLibrary] = useState("GO_Biological_Process_2023");
  const [externalApproved, setExternalApproved] = useState(false);
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const hasGeoDownloadContext = Boolean(runId && geoDownloadStepId);
  const hasDeContext = Boolean(runId && differentialExpressionStepId);
  const hasPathwayContext = Boolean(runId && pathwayEnrichmentStepId);

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (query.trim().length < 3) {
      setError("Enter at least three characters to search GEO.");
      return;
    }
    setBusy("search");
    setError(null);
    setUnavailable(false);
    setNotice(null);
    try {
      const result = await searchGeo(query.trim());
      setSearchResults(result);
      setSelected(null);
      setInspection(null);
    } catch (reason) {
      setSearchResults(null);
      setError(reason instanceof Error ? reason.message : "GEO search failed.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setBusy(null);
    }
  }

  async function handleDownload(dataset: GeoDataset) {
    if (!runId || !geoDownloadStepId) {
      setError("Choose an approved research run and GEO-download step in the host workspace first.");
      return;
    }
    setBusy("download");
    setError(null);
    setUnavailable(false);
    setNotice(null);
    try {
      const result = await downloadGeoSeriesMatrix(runId, geoDownloadStepId, dataset.accession);
      setDownloadArtifactId(result.artifact.artifact_id);
      setNotice(`Downloaded ${dataset.accession}; SHA-256 ${result.artifact.sha256}.`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "GEO download failed.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setBusy(null);
    }
  }

  async function handleInspect() {
    if (!runId || !downloadArtifactId) return;
    setBusy("inspect");
    setError(null);
    setNotice(null);
    try {
      const result = await inspectGeoArtifact(runId, downloadArtifactId);
      setInspection(result);
      setNotice("Structural inspection completed. Integer-like values are not proof of raw counts.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "GEO inspection failed.");
    } finally {
      setBusy(null);
    }
  }

  async function handleDifferentialExpression(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!runId || !differentialExpressionStepId || !countsFile || !metadataFile) return;
    setBusy("differential-expression");
    setError(null);
    setNotice(null);
    setAnalysis(null);
    try {
      const result = await runDifferentialExpression(runId, differentialExpressionStepId, {
        countsFile,
        metadataFile,
        conditionColumn: conditionColumn.trim(),
        testedLevel: testedLevel.trim(),
        referenceLevel: referenceLevel.trim(),
        alpha: Number(alpha),
        nCpus: 2,
      });
      setAnalysis(result);
      setNotice("Differential-expression analysis completed. Review its design and limitations before interpretation.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Differential-expression analysis failed.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setBusy(null);
    }
  }

  async function handlePathways(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!runId || !pathwayEnrichmentStepId || !externalApproved) return;
    const genes = genesText.split(/[\s,;]+/).map((value) => value.trim()).filter(Boolean);
    if (genes.length === 0) {
      setError("Provide at least one gene identifier.");
      return;
    }
    setBusy("pathways");
    setError(null);
    setNotice(null);
    setAnalysis(null);
    try {
      const result = await runPathwayEnrichment(runId, pathwayEnrichmentStepId, {
        genes,
        gene_set_library: geneSetLibrary.trim(),
        external_service_approved: true,
        cutoff: 0.05,
      });
      setAnalysis(result);
      setNotice("Enrichr returned a result. This is over-representation, not proof of pathway activation.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Pathway enrichment failed.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="science-plugin science-plugin-transcriptomics" data-research-id={researchId ?? ""}>
      <header className="science-plugin__header">
        <div>
          <p className="science-plugin__eyebrow">TRANSCRIPTOMICS · GEO · PyDESeq2 · ENRICHR</p>
          <h2>Explore expression datasets</h2>
          <p className="science-plugin__lede">
            Discover GEO Series, inspect downloaded matrices, and run existing approval-gated analysis operations.
          </p>
        </div>
        <span className="science-plugin__source">NCBI GEO</span>
      </header>

      {!hasGeoDownloadContext && (
        <div className="science-plugin__notice">
          <strong>Research run context required for execution</strong>
          <span>Discovery is available now. Downloads and analyses require the host to supply an approved run and matching step ID.</span>
        </div>
      )}
      <form className="science-plugin__search" onSubmit={(event) => void handleSearch(event)}>
        <label className="science-plugin__sr-only" htmlFor="geo-query">GEO search query</label>
        <input id="geo-query" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="e.g. schizophrenia prefrontal cortex RNA-seq" maxLength={500} />
        <button type="submit" disabled={busy === "search"}>{busy === "search" ? "Searching…" : "Search GEO"}</button>
      </form>

      {error && <div className={unavailable ? "science-plugin__notice" : "science-plugin__error"} role="alert"><strong>{unavailable ? "Service unavailable" : "Operation failed"}</strong><span>{error}</span></div>}
      {notice && <p className="science-plugin__success" role="status">{notice}</p>}
      {searchResults && searchResults.results.length === 0 && <div className="science-plugin__empty"><strong>No GEO Series matched</strong><span>Try alternate disease, tissue, organism or platform terms.</span></div>}

      {searchResults && searchResults.results.length > 0 && (
        <div className="science-plugin__datasets">
          <div className="science-plugin__result-heading"><strong>{searchResults.total_results.toLocaleString()} GEO Series matched</strong><span>Showing {searchResults.results.length}</span></div>
          {searchResults.results.map((dataset) => (
            <article className="science-plugin__dataset" key={dataset.accession}>
              <div>
                <div className="science-plugin__dataset-title"><strong>{dataset.title}</strong><span>{dataset.accession}</span></div>
                <p>{dataset.summary || "No summary supplied by GEO."}</p>
                <small>{dataset.organism || "Organism not specified"} · {dataset.sample_count ?? "Sample count not supplied"} samples · {dataset.publication_date || "Date not supplied"}</small>
              </div>
              <div className="science-plugin__actions">
                <a href={dataset.record_url} target="_blank" rel="noreferrer">GEO record ↗</a>
                <button type="button" className="science-plugin__button-secondary" onClick={() => setSelected(dataset)}>Select</button>
                <button type="button" disabled={!hasGeoDownloadContext || busy === "download"} onClick={() => void handleDownload(dataset)}>Download matrix</button>
              </div>
            </article>
          ))}
        </div>
      )}

      {selected && (
        <div className="science-plugin__selected">
          <strong>Selected Series: {selected.accession}</strong>
          <span>{selected.title}</span>
          <a href={selected.series_matrix_url} target="_blank" rel="noreferrer">Series Matrix source ↗</a>
        </div>
      )}
      {downloadArtifactId && (
        <div className="science-plugin__inspection">
          <span>Downloaded artifact ID: <code>{downloadArtifactId}</code></span>
          <button type="button" className="science-plugin__button-secondary" disabled={busy === "inspect"} onClick={() => void handleInspect()}>
            {busy === "inspect" ? "Inspecting…" : "Inspect Series Matrix"}
          </button>
        </div>
      )}
      {inspection && (
        <div className="science-plugin__inspection-result">
          <strong>Structural inspection · {inspection.inspection.accession}</strong>
          <div className="science-plugin__stats">
            <span>{inspection.inspection.sample_count} samples</span>
            <span>{inspection.inspection.gene_rows} feature rows</span>
            <span>{inspection.inspection.may_be_integer_like ? "Integer-like cells" : "Not integer-like"}</span>
          </div>
          <p>{inspection.inspection.raw_count_status}</p>
          {inspection.inspection.warnings.map((warning) => <small key={warning}>{warning}</small>)}
        </div>
      )}

      <div className="science-plugin__analysis-grid">
        <form className="science-plugin__analysis-form" onSubmit={(event) => void handleDifferentialExpression(event)}>
          <p className="science-plugin__eyebrow">DIFFERENTIAL EXPRESSION</p>
          <h3>Run PyDESeq2</h3>
          <label>Raw count matrix<input type="file" accept=".csv,.tsv,.txt" onChange={(event) => setCountsFile(event.target.files?.[0] ?? null)} /></label>
          <label>Sample metadata<input type="file" accept=".csv,.tsv,.txt" onChange={(event) => setMetadataFile(event.target.files?.[0] ?? null)} /></label>
          <label>Condition column<input value={conditionColumn} onChange={(event) => setConditionColumn(event.target.value)} /></label>
          <div className="science-plugin__field-pair">
            <label>Tested level<input value={testedLevel} onChange={(event) => setTestedLevel(event.target.value)} /></label>
            <label>Reference level<input value={referenceLevel} onChange={(event) => setReferenceLevel(event.target.value)} /></label>
          </div>
          <label>Adjusted p-value threshold<input type="number" min="0.0001" max="0.9999" step="0.01" value={alpha} onChange={(event) => setAlpha(event.target.value)} /></label>
          <button type="submit" disabled={!hasDeContext || !countsFile || !metadataFile || busy !== null}>
            {busy === "differential-expression" ? "Running…" : "Run differential expression"}
          </button>
          <small>Requires raw non-negative integer counts and exact sample-ID matching. Processed GEO values are not automatically valid DESeq2 inputs.</small>
        </form>

        <form className="science-plugin__analysis-form" onSubmit={(event) => void handlePathways(event)}>
          <p className="science-plugin__eyebrow">PATHWAY ANALYSIS</p>
          <h3>Run Enrichr</h3>
          <label>Gene identifiers<textarea rows={4} value={genesText} onChange={(event) => setGenesText(event.target.value)} placeholder="One gene ID per line, or comma-separated" /></label>
          <label>Gene-set library<input value={geneSetLibrary} onChange={(event) => setGeneSetLibrary(event.target.value)} /></label>
          <label className="science-plugin__approval">
            <input type="checkbox" checked={externalApproved} onChange={(event) => setExternalApproved(event.target.checked)} />
            I approve sending these gene identifiers to the external Enrichr service.
          </label>
          <button type="submit" disabled={!hasPathwayContext || !externalApproved || genesText.trim().length === 0 || busy !== null}>
            {busy === "pathways" ? "Submitting…" : "Run pathway enrichment"}
          </button>
          <small>External transfer is explicit. Enrichment is not proof of pathway activation or causal mechanism.</small>
        </form>
      </div>

      {analysis && (
        <div className="science-plugin__analysis-result">
          <strong>{analysis.analysis.method}</strong>
          {analysis.analysis.sample_count !== undefined && <span>{analysis.analysis.sample_count} samples · {analysis.analysis.gene_count_tested} genes tested · {analysis.analysis.significant_gene_count} significant at α={alpha}</span>}
          {analysis.analysis.input_gene_count !== undefined && <span>{analysis.analysis.input_gene_count} input genes · {analysis.analysis.enriched_term_count} enriched terms</span>}
          {(analysis.analysis.limitations || []).map((limitation) => <small key={limitation}>{limitation}</small>)}
          {analysis.artifacts && Object.entries(analysis.artifacts).map(([key, artifact]) => artifact && <small key={key}>{key}: {artifact.name} · SHA-256 {artifact.sha256}</small>)}
          {analysis.result_artifact && <small>Result artifact: {analysis.result_artifact.name} · SHA-256 {analysis.result_artifact.sha256}</small>}
        </div>
      )}
      <footer className="science-plugin__footnote">
        Backend run/step approval remains authoritative. No operation is reported as complete until the API returns a persisted result.
      </footer>
    </section>
  );
}
