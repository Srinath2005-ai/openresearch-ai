import { useState, type FormEvent } from "react";
import {
  fetchPubMedAbstract,
  PluginApiError,
  searchPubMed,
  type PubMedAbstract,
  type PubMedSearchResponse,
} from "./api";
import "./styles.css";

export interface LiteraturePluginProps {
  researchId: string | null;
}

export default function LiteraturePlugin({ researchId }: LiteraturePluginProps) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<PubMedSearchResponse | null>(null);
  const [selectedAbstract, setSelectedAbstract] = useState<PubMedAbstract | null>(null);
  const [loadingSearch, setLoadingSearch] = useState(false);
  const [loadingAbstract, setLoadingAbstract] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  async function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalized = query.trim();
    if (normalized.length < 3) {
      setError("Enter at least three characters to search PubMed.");
      return;
    }
    setLoadingSearch(true);
    setError(null);
    setUnavailable(false);
    setSelectedAbstract(null);
    try {
      setResults(await searchPubMed(normalized));
    } catch (reason) {
      setResults(null);
      setError(reason instanceof Error ? reason.message : "PubMed search failed.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setLoadingSearch(false);
    }
  }

  async function openAbstract(pmid: string) {
    setLoadingAbstract(pmid);
    setError(null);
    setUnavailable(false);
    try {
      setSelectedAbstract(await fetchPubMedAbstract(pmid));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not retrieve the abstract.");
      setUnavailable(reason instanceof PluginApiError && reason.status === 503);
    } finally {
      setLoadingAbstract(null);
    }
  }

  return (
    <section className="science-plugin science-plugin-literature" data-research-id={researchId ?? ""}>
      <header className="science-plugin__header">
        <div>
          <p className="science-plugin__eyebrow">LITERATURE SEARCH · PUBMED</p>
          <h2>Find biomedical publications</h2>
          <p className="science-plugin__lede">
            Search bibliographic metadata and inspect PubMed abstracts. Search results are candidates,
            not an evidence appraisal.
          </p>
        </div>
        <span className="science-plugin__source">NCBI E-utilities</span>
      </header>

      <form className="science-plugin__search" onSubmit={handleSearch}>
        <label className="science-plugin__sr-only" htmlFor="literature-query">PubMed query</label>
        <input
          id="literature-query"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="e.g. OSMR schizophrenia transcriptomics"
          maxLength={500}
        />
        <button type="submit" disabled={loadingSearch}>
          {loadingSearch ? "Searching…" : "Search PubMed"}
        </button>
      </form>

      {error && (
        <div className={unavailable ? "science-plugin__notice" : "science-plugin__error"} role="alert">
          <strong>{unavailable ? "Service unavailable" : "Search could not complete"}</strong>
          <span>{error}</span>
        </div>
      )}

      {loadingSearch && <p className="science-plugin__muted" role="status">Retrieving PubMed records…</p>}
      {results && results.results.length === 0 && (
        <div className="science-plugin__empty">
          <strong>No PubMed records returned</strong>
          <span>Try a broader synonym, gene name, disease term, or MeSH phrase.</span>
        </div>
      )}
      {results && results.results.length > 0 && (
        <div className="science-plugin__results">
          <div className="science-plugin__result-heading">
            <strong>{results.total_results.toLocaleString()} records matched</strong>
            <span>Showing {results.results.length}</span>
          </div>
          {results.results.map((article) => (
            <article className="science-plugin__item" key={article.pmid}>
              <div className="science-plugin__item-main">
                <h3>{article.title}</h3>
                <p>{article.authors.slice(0, 5).join(", ")}{article.authors.length > 5 ? " et al." : ""}</p>
                <div className="science-plugin__metadata">
                  <span>PMID: {article.pmid}</span>
                  {article.publication_year && <span>{article.publication_year}</span>}
                  {article.journal && <span>{article.journal}</span>}
                  {article.doi && <span>DOI: {article.doi}</span>}
                </div>
              </div>
              <div className="science-plugin__item-actions">
                <button
                  type="button"
                  className="science-plugin__button-secondary"
                  disabled={loadingAbstract === article.pmid}
                  onClick={() => void openAbstract(article.pmid)}
                >
                  {loadingAbstract === article.pmid ? "Loading…" : "View abstract"}
                </button>
                <a href={article.url} target="_blank" rel="noreferrer">PubMed record ↗</a>
              </div>
            </article>
          ))}
        </div>
      )}

      {selectedAbstract && (
        <aside className="science-plugin__detail" aria-live="polite">
          <div className="science-plugin__detail-heading">
            <div>
              <p className="science-plugin__eyebrow">ABSTRACT · PMID {selectedAbstract.pmid}</p>
              <h3>{selectedAbstract.title}</h3>
            </div>
            <button type="button" className="science-plugin__icon-button" onClick={() => setSelectedAbstract(null)} aria-label="Close abstract">×</button>
          </div>
          <p className="science-plugin__abstract">{selectedAbstract.abstract}</p>
          <p className="science-plugin__muted">
            Retrieved {new Date(selectedAbstract.retrieved_at).toLocaleString()} · {selectedAbstract.access_note}
          </p>
        </aside>
      )}

      <footer className="science-plugin__footnote">
        PubMed metadata and abstracts are not full text. This plugin does not bypass access controls,
        infer open-access status, or automatically save reviewed evidence.
      </footer>
    </section>
  );
}
