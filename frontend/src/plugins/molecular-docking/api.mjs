import { authenticatedFetch } from "../../auth/keycloak.ts";
const RUNS_PATH = "/api/v1/research/runs";

export class DockingApiError extends Error {
  constructor(message, status, detail = null) {
    super(message);
    this.name = "DockingApiError";
    this.status = status;
    this.detail = detail;
  }
}

function urlFor(path, baseUrl) {
  return (baseUrl || "").replace(/\/$/, "") + path;
}

async function responsePayload(response) {
  const raw = await response.text();
  if (!response.ok) {
    let detail = raw;
    let message = "Request failed (" + response.status + ")";
    try {
      const payload = raw ? JSON.parse(raw) : {};
      if (payload && typeof payload === "object" && "detail" in payload) {
        detail = payload.detail;
        message = typeof detail === "string" ? detail : JSON.stringify(detail);
      } else if (raw) {
        message = raw.slice(0, 800);
      }
    } catch {
      if (raw) message = raw.slice(0, 800);
    }
    throw new DockingApiError(message, response.status, detail);
  }

  if (!raw) return null;
  try {
    return JSON.parse(raw);
  } catch {
    throw new Error("The API returned malformed JSON.");
  }
}

async function requestJson(path, init = {}, options = {}) {
  const fetchImpl = options.fetchImpl || authenticatedFetch;
  if (typeof fetchImpl !== "function") {
    throw new Error("Fetch is not available in this browser.");
  }

  const headers = new Headers(init.headers || {});
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetchImpl(urlFor(path, options.baseUrl), {
    ...init,
    headers,
    credentials: "same-origin",
    signal: options.signal,
  });
  return responsePayload(response);
}

export function getResearchRuns(researchId, options = {}) {
  const query = "?research_id=" + encodeURIComponent(researchId) + "&limit=100";
  return requestJson(RUNS_PATH + query, {}, options);
}

export function getResearchRun(runId, options = {}) {
  return requestJson(RUNS_PATH + "/" + encodeURIComponent(runId), {}, options);
}

export function getRunArtifacts(runId, options = {}) {
  return requestJson(
    RUNS_PATH + "/" + encodeURIComponent(runId) + "/artifacts",
    {},
    options,
  );
}

export function decideStepApproval(runId, stepId, decision, rationale, options = {}) {
  return requestJson(
    RUNS_PATH + "/" + encodeURIComponent(runId) +
      "/steps/" + encodeURIComponent(stepId) + "/approval",
    {
      method: "POST",
      body: JSON.stringify({ decision, rationale }),
    },
    options,
  );
}

export function executeVinaDocking(runId, stepId, request, receptorFile, ligandFile, options = {}) {
  const form = new FormData();
  form.append("request_json", JSON.stringify(request));
  form.append("receptor_file", receptorFile, receptorFile.name);
  form.append("ligand_file", ligandFile, ligandFile.name);

  return requestJson(
    "/api/v1/plugins/openresearch.molecular-docking/runs/" + encodeURIComponent(runId) +
      "/steps/" + encodeURIComponent(stepId) + "/vina",
    {
      method: "POST",
      body: form,
    },
    options,
  );
}
