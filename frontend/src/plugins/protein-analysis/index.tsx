import { useState, type FormEvent } from "react";
import {
  downloadAlphaFoldStructure,
  getAlphaFoldPrediction,
  PluginApiError,
  searchUniProt,
  type ProteinRecord,
  type StructurePrediction,
} from "./api";
import "./styles.css";

export interface ProteinAnalysisPluginProps {
  researchId: string | null;
  runId?: string | null;
  stepId?: string | null;
}

export default function ProteinAnalysisPlugin({
  researchId,
  runId = null,
  stepId = null,
}: ProteinAnalysisPluginProps) {
  const [geneSymbol, setGeneSymbol] = useState("");
  const [records, setRecords] = useState<ProteinRecord[]>([]);
  const [selected, setSelected] = useState<ProteinRecord | null>(null);
  const [prediction, setPrediction] = useState<StructurePrediction | null>(null);
  const [format, setFormat] = useState<"cif" | "pdb">("cif");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [artifact, setArtifact] = useState<{ name: string; sha256: string; artifact_id: string } | null>(null);

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!geneSymbol.trim()) return;
    setBusy("search");
    setError(null);
    setUnavailable(false);
    setNotice(null);
    setSelected(null);
    setPrediction(null);
    setArtifact(null);
    try {
      setRecords(await searchUniProt(geneSymbol.trim()));
    } catch (reason) {
      setRecords([]);
      setError(reason instanceof Error ? reason.message : "UniProt search failed.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setBusy(null);
    }
  }

  async function chooseProtein(record: ProteinRecord) {
    setSelected(record);
    setPrediction(null);
    setArtifact(null);
    setBusy("prediction");
    setError(null);
    setUnavailable(false);
    try {
      setPrediction(await getAlphaFoldPrediction(record.accession));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "AlphaFold metadata could not be retrieved.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setBusy(null);
    }
  }

  async function handleDownload() {
    if (!runId || !stepId || !selected) {
      setError("A run and an approved AlphaFold-download step are required.");
      return;
    }
    setBusy("download");
    setError(null);
    setNotice(null);
    try {
      const result = await downloadAlphaFoldStructure(runId, stepId, selected.accession, format);
      setArtifact(result.artifact);
      setNotice(`Predicted coordinate file saved. SHA-256: ${result.artifact.sha256}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Structure download failed.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="science-plugin science-plugin-protein" data-research-id={researchId ?? ""}>
      <header className="science-plugin__header">
        <div>
          <p className="science-plugin__eyebrow">PROTEIN ANALYSIS · UNIPROT · ALPHAFOLD DB</p>
          <h2>Resolve a protein target</h2>
          <p className="science-plugin__lede">
            Review UniProt sequence records and look up predicted AlphaFold models. Predicted coordinates
            are not experimentally determined structures.
          </p>
        </div>
        <span className="science-plugin__source">UniProt + EMBL-EBI</span>
      </header>

      <form className="science-plugin__search" onSubmit={(event) => void handleSearch(event)}>
        <label className="science-plugin__sr-only" htmlFor="protein-gene">Gene symbol</label>
        <input id="protein-gene" value={geneSymbol} onChange={(event) => setGeneSymbol(event.target.value)} placeholder="Gene symbol, e.g. OSMR" maxLength={30} />
        <button type="submit" disabled={busy !== null}>{busy === "search" ? "Searching…" : "Search UniProt"}</button>
      </form>

      {error && <div className={unavailable ? "science-plugin__notice" : "science-plugin__error"} role="alert"><strong>{unavailable ? "Service unavailable" : "Request failed"}</strong><span>{error}</span></div>}
      {notice && <p className="science-plugin__success" role="status">{notice}</p>}
      {busy === "search" && <p className="science-plugin__muted" role="status">Resolving protein records…</p>}
      {records.length === 0 && !busy && geneSymbol.trim().length > 0 && !error && <div className="science-plugin__empty"><strong>No protein records returned</strong><span>Try a current gene symbol or verify the organism.</span></div>}

      {records.length > 0 && (
        <div className="science-plugin__results">
          <div className="science-plugin__result-heading"><strong>{records.length} candidate records</strong><span>Human taxon by default</span></div>
          {records.map((record) => (
            <article className={selected?.accession === record.accession ? "science-plugin__protein-row science-plugin__protein-row--selected" : "science-plugin__protein-row"} key={record.accession}>
              <div>
                <strong>{record.protein_name}</strong>
                <small>{record.accession} · {record.gene_symbol || "Gene symbol not supplied"} · {record.organism} · {record.sequence_length} aa</small>
              </div>
              <button type="button" className="science-plugin__button-secondary" disabled={busy !== null} onClick={() => void chooseProtein(record)}>
                {selected?.accession === record.accession && busy === "prediction" ? "Loading…" : "Inspect"}
              </button>
            </article>
          ))}
        </div>
      )}

      {selected && (
        <section className="science-plugin__detail">
          <p className="science-plugin__eyebrow">UNIPROT RECORD · {selected.accession}</p>
          <h3>{selected.protein_name}</h3>
          <p>{selected.organism} · {selected.sequence_length} amino acids</p>
          <a href={selected.uniprot_url} target="_blank" rel="noreferrer">Open UniProt record ↗</a>
          <details>
            <summary>Show sequence</summary>
            <pre className="science-plugin__sequence">{selected.sequence.match(/.{1,60}/g)?.join("\n") ?? selected.sequence}</pre>
          </details>
          <div className="science-plugin__prediction">
            <strong>AlphaFold prediction</strong>
            {busy === "prediction" && <span>Retrieving prediction metadata…</span>}
            {prediction && (
              <>
                <span>Model: {prediction.model_id}{prediction.model_version ? ` · version ${prediction.model_version}` : ""}</span>
                <p>{prediction.confidence_summary}</p>
                <div className="science-plugin__links">
                  {prediction.pdb_url && <a href={prediction.pdb_url} target="_blank" rel="noreferrer">PDB coordinate source ↗</a>}
                  {prediction.mmcif_url && <a href={prediction.mmcif_url} target="_blank" rel="noreferrer">mmCIF coordinate source ↗</a>}
                  {prediction.pae_url && <a href={prediction.pae_url} target="_blank" rel="noreferrer">PAE metadata ↗</a>}
                </div>
                <div className="science-plugin__download">
                  <select aria-label="Structure file format" value={format} onChange={(event) => setFormat(event.target.value as "cif" | "pdb")}>
                    <option value="cif">mmCIF</option>
                    <option value="pdb">PDB</option>
                  </select>
                  <button type="button" disabled={!runId || !stepId || busy !== null} onClick={() => void handleDownload()}>
                    {busy === "download" ? "Saving…" : "Save predicted structure"}
                  </button>
                </div>
              </>
            )}
            {!prediction && busy !== "prediction" && !error && <span>No AlphaFold prediction is available for this accession.</span>}
          </div>
          {artifact && <div className="science-plugin__artifact"><strong>Registered artifact</strong><span>{artifact.name}</span><small>Artifact ID: {artifact.artifact_id}</small><small>SHA-256: {artifact.sha256}</small></div>}
        </section>
      )}
      <footer className="science-plugin__footnote">
        A UniProt sequence and an AlphaFold predicted structure are different evidence types. Model confidence is not experimental validation, binding evidence, or proof of target engagement.
      </footer>
    </section>
  );
}
