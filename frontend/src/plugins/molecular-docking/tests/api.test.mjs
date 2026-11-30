import test from "node:test";
import assert from "node:assert/strict";
import {
  decideStepApproval,
  DockingApiError,
  executeVinaDocking,
  getResearchRuns,
  getRunArtifacts,
} from "../api.mjs";

function jsonResponse(payload, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

test("loads runs in the current research case scope", async () => {
  let seenUrl = "";
  const response = await getResearchRuns("case-1", {
    baseUrl: "http://localhost",
    fetchImpl: async (url) => {
      seenUrl = String(url);
      return jsonResponse([{ run_id: "run-1" }]);
    },
  });
  assert.equal(seenUrl, "http://localhost/api/v1/research/runs?research_id=case-1&limit=100");
  assert.equal(response[0].run_id, "run-1");
});

test("approval uses the existing step approval endpoint and rationale contract", async () => {
  let seenUrl = "";
  let seenBody = "";
  const run = await decideStepApproval("run-1", "step-1", "approve", "Reviewed the proposed inputs.", {
    fetchImpl: async (url, init) => {
      seenUrl = String(url);
      seenBody = String(init.body);
      return jsonResponse({ run_id: "run-1", status: "approved" });
    },
  });
  assert.ok(seenUrl.endsWith("/run-1/steps/step-1/approval"));
  assert.deepEqual(JSON.parse(seenBody), {
    decision: "approve",
    rationale: "Reviewed the proposed inputs.",
  });
  assert.equal(run.status, "approved");
});

test("execution sends the exact multipart field names expected by the Vina endpoint", async () => {
  let seenUrl = "";
  let form;
  const receptor = Object.assign(new Blob(["ATOM receptor"]), { name: "receptor.pdbqt" });
  const ligand = Object.assign(new Blob(["ATOM ligand"]), { name: "ligand.pdbqt" });
  await executeVinaDocking(
    "run-1",
    "step-1",
    { receptor_filename: "receptor.pdbqt", ligand_filename: "ligand.pdbqt" },
    receptor,
    ligand,
    {
      fetchImpl: async (url, init) => {
        seenUrl = String(url);
        form = init.body;
        return jsonResponse({ result: { best_affinity_kcal_mol: -7.1 } });
      },
    },
  );
  assert.ok(seenUrl.endsWith("/api/v1/plugins/openresearch.molecular-docking/runs/run-1/steps/step-1/vina"));
  assert.ok(form instanceof FormData);
  assert.equal(form.get("request_json") !== null, true);
  assert.equal(form.get("receptor_file") !== null, true);
  assert.equal(form.get("ligand_file") !== null, true);
});

test("surfaces missing Docker or pinned-image configuration as the backend 503 detail", async () => {
  await assert.rejects(
    getResearchRuns("case-1", {
      fetchImpl: async () => jsonResponse({ detail: "Docker executable was not found" }, 503),
    }),
    (error) => error instanceof DockingApiError &&
      error.status === 503 &&
      error.message === "Docker executable was not found",
  );
});

test("surfaces approval conflicts and API failures instead of treating them as success", async () => {
  await assert.rejects(
    executeVinaDocking(
      "run-1",
      "step-1",
      {},
      Object.assign(new Blob(["x"]), { name: "r.pdbqt" }),
      Object.assign(new Blob(["y"]), { name: "l.pdbqt" }),
      { fetchImpl: async () => jsonResponse({ detail: "This step has not been approved for execution" }, 409) },
    ),
    (error) => error instanceof DockingApiError && error.status === 409,
  );
});

test("loads result artifact records for rendering and download links", async () => {
  const artifacts = await getRunArtifacts("run-1", {
    fetchImpl: async () => jsonResponse([
      { artifact_id: "pose-1", name: "docked_poses.pdbqt", kind: "docking_result", sha256: "a".repeat(64) },
      { artifact_id: "log-1", name: "vina.log", kind: "other", sha256: "b".repeat(64) },
    ]),
  });
  assert.equal(artifacts.length, 2);
  assert.equal(artifacts[0].kind, "docking_result");
});

test("forwards abort signals so unmounted or navigated-away views can stop waiting", async () => {
  const controller = new AbortController();
  let capturedSignal;
  const pending = getResearchRuns("case-1", {
    signal: controller.signal,
    fetchImpl: (_url, init) => new Promise((_resolve, reject) => {
      capturedSignal = init.signal;
      capturedSignal.addEventListener("abort", () => {
        const error = new Error("Request aborted");
        error.name = "AbortError";
        reject(error);
      }, { once: true });
    }),
  });
  controller.abort();
  await assert.rejects(pending, (error) => error && error.name === "AbortError");
  assert.equal(capturedSignal.aborted, true);
});
