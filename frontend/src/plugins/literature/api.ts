export interface PubMedArticle {
  pmid: string;
  title: string;
  authors: string[];
  publication_year: number | null;
  doi: string | null;
  journal: string | null;
  url: string;
}

export interface PubMedSearchResponse {
  query: string;
  total_results: number;
  results: PubMedArticle[];
}

export interface PubMedAbstract {
  pmid: string;
  title: string;
  abstract: string;
  authors: string[];
  journal: string | null;
  publication_year: number | null;
  url: string;
  retrieved_at: string;
  access_note: string;
}

export class PluginApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
    this.name = "PluginApiError";
  }
}

async function requestJson<T>(path: string, fallbackPath?: string): Promise<T> {
  let response = await fetch(path, { credentials: "same-origin" });
  if (response.status === 404 && fallbackPath) {
    response = await fetch(fallbackPath, { credentials: "same-origin" });
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const payload: unknown = await response.json();
      if (payload && typeof payload === "object" && "detail" in payload) {
        message = String(payload.detail);
      }
    } catch {
      // Keep the status-based message for non-JSON responses.
    }
    throw new PluginApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export function searchPubMed(query: string, limit = 20): Promise<PubMedSearchResponse> {
  const params = new URLSearchParams({ query, limit: String(limit) });
  return requestJson(
    `/api/v1/plugins/openresearch.literature_search/search?${params}`,
    `/api/v1/literature/pubmed/search?${params}`,
  );
}

export function fetchPubMedAbstract(pmid: string): Promise<PubMedAbstract> {
  const encoded = encodeURIComponent(pmid);
  return requestJson(
    `/api/v1/plugins/openresearch.literature_search/${encoded}/abstract`,
    `/api/v1/literature/pubmed/${encoded}/abstract`,
  );
}
