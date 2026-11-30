import { downloadAuthenticatedFile } from "../../../auth/keycloak";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
} from "react";
import {
  decideStepApproval,
  executeVinaDocking,
  getResearchRun,
  getResearchRuns,
  getRunArtifacts,
} from "../api.mjs";
import {
  canExecuteDocking,
  inspectPdbqtText,
  PREVIEW_BYTES,
  validateDockingParameters,
  validatePdbqtSelection,
} from "../domain.mjs";
import type {
  DockingRequest,
  PdbqtPreview,
  ResearchRunRecord,
  RunArtifactRecord,
} from "../types";
import "./molecular-docking.css";

export interface MolecularDockingPanelProps {
  /** Active research case/project scope supplied by the platform host. */
  researchId: string;
  /** Optional run to focus when the host opens this contribution. */
  initialRunId?: string | null;
}

interface PreviewState extends PdbqtPreview {
  loading: boolean;
  error: string | null;
}

const EMPTY_PREVIEW: PreviewState = {
  atomCount: 0,
  residueCount: 0,
  atomTypes: [],
  malformedCoordinateCount: 0,
  previewTruncated: false,
  loading: false,
  error: null,
};

function friendlyError(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "An unexpected error occurred while communicating with the research API.";
}

function isAbortError(error: unknown): boolean {
  return error instanceof Error && error.name === "AbortError";
}

function formatBytes(size: number): string {
  if (size < 1024) return size + " B";
  if (size < 1024 * 1024) return (size / 1024).toFixed(1) + " KB";
  return (size / (1024 * 1024)).toFixed(1) + " MB";
}

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function prettyStatus(value: string): string {
  return value.replaceAll("_", " ");
}

function statusTone(value: string): string {
  if (value === "completed" || value === "approved") return "success";
  if (value === "failed" || value === "rejected" || value === "cancelled") return "danger";
  if (value === "running" || value === "awaiting_approval" || value === "pending") return "pending";
  return "neutral";
}

function valueAsText(value: unknown): string {
  return typeof value === "string" || typeof value === "number" ? String(value) : "—";
}

function parseNumberInput(value: string): number {
  return value.trim().length > 0 ? Number(value) : Number.NaN;
}

function makeRequest(
  justification: string,
  receptorFile: File,
  ligandFile: File,
  values: {
    centerX: string;
    centerY: string;
    centerZ: string;
    sizeX: string;
    sizeY: string;
    sizeZ: string;
    exhaustiveness: string;
    numModes: string;
    cpuCount: string;
    timeoutSeconds: string;
  },
): DockingRequest {
  return {
    justification,
    receptor_filename: receptorFile.name,
    ligand_filename: ligandFile.name,
    center_x: parseNumberInput(values.centerX),
    center_y: parseNumberInput(values.centerY),
    center_z: parseNumberInput(values.centerZ),
    size_x: parseNumberInput(values.sizeX),
    size_y: parseNumberInput(values.sizeY),
    size_z: parseNumberInput(values.sizeZ),
    exhaustiveness: parseNumberInput(values.exhaustiveness),
    num_modes: parseNumberInput(values.numModes),
    cpu_count: parseNumberInput(values.cpuCount),
    timeout_seconds: parseNumberInput(values.timeoutSeconds),
  };
}

function PreviewCard({
  label,
  file,
  preview,
}: {
  label: string;
  file: File | null;
  preview: PreviewState;
}) {
  if (!file) {
    return (
      <div className="mdock-preview mdock-preview-empty">
        <span className="mdock-preview-label">{label}</span>
        <span className="mdock-muted">No file selected</span>
      </div>
    );
  }

  return (
    <div className="mdock-preview">
      <div className="mdock-preview-heading">
        <span className="mdock-preview-label">{label}</span>
        <strong>{file.name}</strong>
        <span className="mdock-muted">{formatBytes(file.size)}</span>
      </div>
      {preview.loading ? (
        <p className="mdock-muted">Inspecting the file preview…</p>
      ) : preview.error ? (
        <p className="mdock-inline-error">{preview.error}</p>
      ) : (
        <>
          <div className="mdock-preview-stats">
            <div><strong>{preview.atomCount.toLocaleString()}</strong><span>Atom records</span></div>
            <div><strong>{preview.residueCount.toLocaleString()}</strong><span>Residues</span></div>
            <div><strong>{preview.atomTypes.length.toLocaleString()}</strong><span>Atom types</span></div>
          </div>
          {preview.atomTypes.length > 0 && (
            <p className="mdock-type-list">AutoDock types: {preview.atomTypes.join(", ")}</p>
          )}
          {preview.malformedCoordinateCount > 0 && (
            <p className="mdock-inline-error">
              {preview.malformedCoordinateCount} atom record(s) have coordinates that could not be parsed in the preview.
            </p>
          )}
          {preview.previewTruncated && (
            <p className="mdock-muted">
              Preview covers only the first 2 MiB; counts and atom types are partial.
            </p>
          )}
          {!preview.previewTruncated && (
            <p className="mdock-muted">Metadata was inspected locally; backend validation and Vina remain authoritative.</p>
          )}
        </>
      )}
    </div>
  );
}

function ArtifactCard({
  runId,
  artifact,
}: {
  runId: string;
  artifact: RunArtifactRecord;
}) {
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const downloadUrl = "/api/v1/research/runs/" + encodeURIComponent(runId) +
    "/artifacts/" + encodeURIComponent(artifact.artifact_id) + "/download";

  return (
    <article className="mdock-artifact">
      <div className="mdock-artifact-main">
        <span className="mdock-artifact-kind">{prettyStatus(artifact.kind)}</span>
        <button
          type="button"
          className="mdock-artifact-link"
          onClick={() => {
            void downloadAuthenticatedFile(downloadUrl, artifact.name)
              .then(() => setDownloadError(null))
              .catch((reason: unknown) => {
                setDownloadError(
                  reason instanceof Error ? reason.message : "Artifact download failed.",
                );
              });
          }}
        >
          {artifact.name}
        </button>
        {downloadError && <span className="mdock-inline-error" role="alert">{downloadError}</span>}
        <span className="mdock-muted">{formatBytes(artifact.size_bytes)}</span>
      </div>
      <details className="mdock-provenance">
        <summary>Checksum and provenance</summary>
        <dl>
          <dt>SHA-256</dt>
          <dd><code>{artifact.sha256}</code></dd>
          <dt>Created</dt>
          <dd>{formatDate(artifact.created_at)}</dd>
          <dt>Provenance</dt>
          <dd><pre>{JSON.stringify(artifact.provenance, null, 2)}</pre></dd>
        </dl>
      </details>
    </article>
  );
}

export function MolecularDockingPanel({
  researchId,
  initialRunId = null,
}: MolecularDockingPanelProps) {
  const [runs, setRuns] = useState<ResearchRunRecord[]>([]);
  const [runsLoading, setRunsLoading] = useState(true);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(initialRunId);
  const [run, setRun] = useState<ResearchRunRecord | null>(null);
  const [selectedStepId, setSelectedStepId] = useState<string | null>(null);
  const [artifacts, setArtifacts] = useState<RunArtifactRecord[]>([]);
  const [detailsLoading, setDetailsLoading] = useState(false);
  const [approvalBusy, setApprovalBusy] = useState(false);
  const [executionBusy, setExecutionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [approvalRationale, setApprovalRationale] = useState("");
  const [receptorFile, setReceptorFile] = useState<File | null>(null);
  const [ligandFile, setLigandFile] = useState<File | null>(null);
  const [receptorPreview, setReceptorPreview] = useState<PreviewState>(EMPTY_PREVIEW);
  const [ligandPreview, setLigandPreview] = useState<PreviewState>(EMPTY_PREVIEW);
  const [justification, setJustification] = useState("");
  const [centerX, setCenterX] = useState("0");
  const [centerY, setCenterY] = useState("0");
  const [centerZ, setCenterZ] = useState("0");
  const [sizeX, setSizeX] = useState("20");
  const [sizeY, setSizeY] = useState("20");
  const [sizeZ, setSizeZ] = useState("20");
  const [exhaustiveness, setExhaustiveness] = useState("8");
  const [numModes, setNumModes] = useState("9");
  const [cpuCount, setCpuCount] = useState("2");
  const [timeoutSeconds, setTimeoutSeconds] = useState("900");

  const runsSequence = useRef(0);
  const detailSequence = useRef(0);
  const receptorPreviewSequence = useRef(0);
  const ligandPreviewSequence = useRef(0);
  const selectedRunRef = useRef<string | null>(selectedRunId);
  const researchIdRef = useRef(researchId);
  const executionController = useRef<AbortController | null>(null);

  useEffect(() => {
    selectedRunRef.current = selectedRunId;
  }, [selectedRunId]);

  useEffect(() => {
    researchIdRef.current = researchId;
  }, [researchId]);

  useEffect(() => {
    const controller = new AbortController();
    const sequence = ++runsSequence.current;
    setRunsLoading(true);
    setError(null);
    setRuns([]);
    setRun(null);
    setArtifacts([]);
    setSelectedRunId(null);
    setSelectedStepId(null);

    getResearchRuns(researchId, { signal: controller.signal })
      .then((items) => {
        if (controller.signal.aborted || sequence !== runsSequence.current) return;
        setRuns(items);
        const preferred = initialRunId && items.some((item) => item.run_id === initialRunId)
          ? initialRunId
          : (items[0]?.run_id ?? null);
        selectedRunRef.current = preferred;
        setSelectedRunId(preferred);
      })
      .catch((loadError: unknown) => {
        if (!controller.signal.aborted && sequence === runsSequence.current) {
          setError(friendlyError(loadError));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted && sequence === runsSequence.current) {
          setRunsLoading(false);
        }
      });

    return () => controller.abort();
  }, [researchId, initialRunId]);

  useEffect(() => {
    const sequence = ++detailSequence.current;
    if (!selectedRunId) {
      setRun(null);
      setArtifacts([]);
      setSelectedStepId(null);
      setDetailsLoading(false);
      return;
    }

    const controller = new AbortController();
    setDetailsLoading(true);
    setRun(null);
    setArtifacts([]);
    setError(null);

    Promise.all([
      getResearchRun(selectedRunId, { signal: controller.signal }),
      getRunArtifacts(selectedRunId, { signal: controller.signal }),
    ])
      .then(([nextRun, nextArtifacts]) => {
        if (controller.signal.aborted || sequence !== detailSequence.current ||
            selectedRunRef.current !== selectedRunId ||
            researchIdRef.current !== researchId) return;
        setRun(nextRun);
        setArtifacts(nextArtifacts);
        const dockingSteps = nextRun.steps.filter(
          (item) => item.execution_operation === "vina_docking",
        );
        setSelectedStepId((previous) =>
          dockingSteps.some((item) => item.step_id === previous)
            ? previous
            : (dockingSteps[0]?.step_id ?? null),
        );
      })
      .catch((loadError: unknown) => {
        if (!controller.signal.aborted && sequence === detailSequence.current) {
          setError(friendlyError(loadError));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted && sequence === detailSequence.current) {
          setDetailsLoading(false);
        }
      });

    return () => controller.abort();
  }, [researchId, selectedRunId]);

  useEffect(() => {
    receptorPreviewSequence.current += 1;
    ligandPreviewSequence.current += 1;
    setReceptorFile(null);
    setLigandFile(null);
    setReceptorPreview(EMPTY_PREVIEW);
    setLigandPreview(EMPTY_PREVIEW);
    setError(null);
    setSuccess(null);
    setApprovalRationale("");
    setJustification("");
  }, [researchId, selectedRunId, selectedStepId]);

  useEffect(() => () => {
    executionController.current?.abort();
  }, []);

  useEffect(() => {
    executionController.current?.abort();
    executionController.current = null;
    setExecutionBusy(false);
  }, [researchId]);

  const dockingSteps = useMemo(
    () => run?.steps.filter((item) => item.execution_operation === "vina_docking") ?? [],
    [run],
  );
  const activeStep = useMemo(
    () => dockingSteps.find((item) => item.step_id === selectedStepId) ?? null,
    [dockingSteps, selectedStepId],
  );

  const request = useMemo(() => {
    if (!receptorFile || !ligandFile) return null;
    return makeRequest(justification, receptorFile, ligandFile, {
      centerX, centerY, centerZ, sizeX, sizeY, sizeZ,
      exhaustiveness, numModes, cpuCount, timeoutSeconds,
    });
  }, [
    justification, receptorFile, ligandFile, centerX, centerY, centerZ,
    sizeX, sizeY, sizeZ, exhaustiveness, numModes, cpuCount, timeoutSeconds,
  ]);

  const fileErrors = receptorFile && ligandFile
    ? validatePdbqtSelection(receptorFile, ligandFile)
    : [];
  const parameterErrors = request ? validateDockingParameters(request) : [];
  const previewErrors = [
    ...(receptorPreview.atomCount === 0 && receptorFile && !receptorPreview.loading
      ? ["The receptor preview contains no ATOM/HETATM records."]
      : []),
    ...(ligandPreview.atomCount === 0 && ligandFile && !ligandPreview.loading
      ? ["The ligand preview contains no ATOM/HETATM records."]
      : []),
    ...(receptorPreview.malformedCoordinateCount > 0
      ? ["Receptor preview contains unparseable atom coordinates."]
      : []),
    ...(ligandPreview.malformedCoordinateCount > 0
      ? ["Ligand preview contains unparseable atom coordinates."]
      : []),
  ];
  const inputsReady = Boolean(
    receptorFile && ligandFile &&
    !receptorPreview.loading && !ligandPreview.loading &&
    !receptorPreview.error && !ligandPreview.error &&
    fileErrors.length === 0 && previewErrors.length === 0,
  );
  const approvalReady = canExecuteDocking(run, activeStep);
  const canExecute = Boolean(
    approvalReady && inputsReady && request &&
    parameterErrors.length === 0 && !executionBusy && !detailsLoading,
  );

  const refreshRun = useCallback(async (
    runId: string,
    signal: AbortSignal,
  ): Promise<ResearchRunRecord | null> => {
    const [freshRun, freshArtifacts] = await Promise.all([
      getResearchRun(runId, { signal }),
      getRunArtifacts(runId, { signal }),
    ]);
    if (signal.aborted ||
        selectedRunRef.current !== runId ||
        researchIdRef.current !== researchId) return null;
    setRun(freshRun);
    setArtifacts(freshArtifacts);
    return freshRun;
  }, [researchId]);

  useEffect(() => {
    if (!executionBusy || !selectedRunId) return undefined;
    const controller = new AbortController();
    let active = true;
    let requestInFlight = false;

    const pollPersistedStatus = async () => {
      if (requestInFlight) return;
      requestInFlight = true;
      try {
        const latest = await getResearchRun(selectedRunId, { signal: controller.signal });
        if (active && !controller.signal.aborted &&
            selectedRunRef.current === selectedRunId &&
            researchIdRef.current === researchId) {
          setRun(latest);
        }
      } catch (pollError) {
        if (!isAbortError(pollError) && active) {
          // Keep the original execution request authoritative for error reporting.
        }
      } finally {
        requestInFlight = false;
      }
    };

    void pollPersistedStatus();
    const interval = window.setInterval(() => void pollPersistedStatus(), 1500);
    return () => {
      active = false;
      window.clearInterval(interval);
      controller.abort();
    };
  }, [executionBusy, selectedRunId, researchId]);

  const previewFile = useCallback(async (
    file: File,
    kind: "receptor" | "ligand",
  ) => {
    const sequenceRef = kind === "receptor" ? receptorPreviewSequence : ligandPreviewSequence;
    const setPreview = kind === "receptor" ? setReceptorPreview : setLigandPreview;
    const sequence = ++sequenceRef.current;
    setPreview({ ...EMPTY_PREVIEW, loading: true });

    try {
      const sample = await file.slice(0, PREVIEW_BYTES).text();
      if (sequence !== sequenceRef.current) return;
      const inspected = inspectPdbqtText(sample);
      setPreview({
        ...inspected,
        previewTruncated: file.size > PREVIEW_BYTES,
        loading: false,
        error: null,
      });
    } catch (previewError) {
      if (sequence !== sequenceRef.current) return;
      setPreview({
        ...EMPTY_PREVIEW,
        loading: false,
        error: friendlyError(previewError),
      });
    }
  }, []);

  const onReceptorChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.currentTarget.files?.[0] ?? null;
    receptorPreviewSequence.current += 1;
    setReceptorFile(file);
    setReceptorPreview(EMPTY_PREVIEW);
    setError(null);
    setSuccess(null);
    if (file) void previewFile(file, "receptor");
  };

  const onLigandChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.currentTarget.files?.[0] ?? null;
    ligandPreviewSequence.current += 1;
    setLigandFile(file);
    setLigandPreview(EMPTY_PREVIEW);
    setError(null);
    setSuccess(null);
    if (file) void previewFile(file, "ligand");
  };

  const onRunChange = (event: ChangeEvent<HTMLSelectElement>) => {
    executionController.current?.abort();
    executionController.current = null;
    setExecutionBusy(false);
    const nextId = event.currentTarget.value || null;
    selectedRunRef.current = nextId;
    setSelectedRunId(nextId);
  };

  const onStepChange = (event: ChangeEvent<HTMLSelectElement>) => {
    setSelectedStepId(event.currentTarget.value || null);
  };

  const submitApproval = async (decision: "approve" | "reject") => {
    if (!run || !activeStep) return;
    if (approvalRationale.trim().length < 5) {
      setError("Approval rationale must contain at least 5 characters.");
      return;
    }

    const controller = new AbortController();
    setApprovalBusy(true);
    setError(null);
    setSuccess(null);
    try {
      await decideStepApproval(
        run.run_id,
        activeStep.step_id,
        decision,
        approvalRationale.trim(),
        { signal: controller.signal },
      );
      const refreshed = await refreshRun(run.run_id, controller.signal);
      if (refreshed && decision === "approve") {
        setSuccess("Approval recorded. Execution is enabled only when the full run and this exact step are approved.");
      } else if (refreshed) {
        setSuccess("The step was rejected and will not be executed.");
      }
    } catch (approvalError) {
      if (!isAbortError(approvalError)) setError(friendlyError(approvalError));
    } finally {
      setApprovalBusy(false);
    }
  };

  const executeDocking = async () => {
    if (!run || !activeStep || !receptorFile || !ligandFile || !request) return;
    setError(null);
    setSuccess(null);

    const controller = new AbortController();
    executionController.current = controller;
    setExecutionBusy(true);

    try {
      const freshRun = await getResearchRun(run.run_id, { signal: controller.signal });
      const freshStep = freshRun.steps.find((item) => item.step_id === activeStep.step_id) ?? null;
      if (!canExecuteDocking(freshRun, freshStep)) {
        setRun(freshRun);
        throw new Error(
          "Execution is blocked. Refresh and resolve the exact step approval; the run must not have pending approvals.",
        );
      }

      const currentFileErrors = validatePdbqtSelection(receptorFile, ligandFile);
      const currentParameterErrors = validateDockingParameters(request);
      if (currentFileErrors.length || currentParameterErrors.length || !inputsReady) {
        throw new Error(
          [...currentFileErrors, ...currentParameterErrors, ...previewErrors].join(" "),
        );
      }

      await executeVinaDocking(
        run.run_id,
        activeStep.step_id,
        request,
        receptorFile,
        ligandFile,
        { signal: controller.signal },
      );

      const updated = await refreshRun(run.run_id, controller.signal);
      if (updated) {
        const completedStep = updated.steps.find((item) => item.step_id === activeStep.step_id);
        if (completedStep?.status === "completed") {
          setSuccess("AutoDock Vina completed. Pose, log and provenance are available below.");
        } else if (completedStep?.status === "failed") {
          setError(completedStep.error_message || "The run step failed.");
        } else {
          setSuccess("The execution request returned. The latest persisted run state is shown below.");
        }
      }
    } catch (executionError) {
      if (!isAbortError(executionError)) {
        setError(friendlyError(executionError));
        const refreshController = new AbortController();
        try {
          await refreshRun(run.run_id, refreshController.signal);
        } catch {
          // Keep the original execution error visible.
        }
      }
    } finally {
      if (executionController.current === controller) {
        executionController.current = null;
        setExecutionBusy(false);
      }
    }
  };

  const stepArtifacts = activeStep
    ? artifacts.filter((item) => item.step_id === activeStep.step_id)
    : [];
  const output = activeStep?.output_manifest ?? {};
  const bestScore = output.best_vina_score_kcal_mol;
  const elapsed = output.elapsed_seconds;
  const containerImage = output.container_image;
  const runApprovedButOtherStepsPending = Boolean(
    activeStep?.approval_status === "approved" && run?.status === "awaiting_approval",
  );

  return (
    <section className="mdock" aria-labelledby="mdock-title">
      <header className="mdock-header">
        <div>
          <p className="mdock-eyebrow">RESEARCH CAPABILITY · STRUCTURAL COMPUTATION</p>
          <h2 id="mdock-title">Molecular docking</h2>
          <p className="mdock-subtitle">
            Run approved AutoDock Vina docking with prepared receptor and ligand PDBQT files.
          </p>
        </div>
        <span className="mdock-security-chip">Isolated execution</span>
      </header>

      <div className="mdock-scientific-warning" role="note">
        <strong>Interpretation boundary</strong>
        A Vina score is a computational pose-ranking score. It is not experimentally measured
        binding affinity, target engagement, or proof of efficacy.
      </div>

      <section className="mdock-card" aria-labelledby="mdock-context-heading">
        <div className="mdock-section-heading">
          <div>
            <p className="mdock-eyebrow">WORKFLOW CONTEXT</p>
            <h3 id="mdock-context-heading">Research run and step</h3>
          </div>
          {run && <span className={"mdock-status mdock-status-" + statusTone(run.status)}>{prettyStatus(run.status)}</span>}
        </div>

        <div className="mdock-context-grid">
          <label className="mdock-field">
            <span>Research run</span>
            <select value={selectedRunId ?? ""} onChange={onRunChange} disabled={runsLoading || executionBusy}>
              <option value="">Select a run</option>
              {runs.map((item) => (
                <option key={item.run_id} value={item.run_id}>
                  {item.title} · {formatDate(item.created_at)}
                </option>
              ))}
            </select>
          </label>
          <label className="mdock-field">
            <span>Vina step</span>
            <select value={selectedStepId ?? ""} onChange={onStepChange} disabled={!dockingSteps.length || executionBusy}>
              <option value="">Select a Vina step</option>
              {dockingSteps.map((item) => (
                <option key={item.step_id} value={item.step_id}>
                  {item.ordinal}. {item.title}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="mdock-context-details">
          <div><span>Research case</span><code>{researchId}</code></div>
          {run && <div><span>Run ID</span><code>{run.run_id}</code></div>}
          {activeStep && <div><span>Step ID</span><code>{activeStep.step_id}</code></div>}
          {activeStep && <div><span>Step operation</span><code>{activeStep.execution_operation}</code></div>}
        </div>

        {runsLoading && <p className="mdock-muted">Loading research runs for this project…</p>}
        {!runsLoading && runs.length === 0 && (
          <p className="mdock-empty">
            No research runs exist for this case yet. Create a research plan containing an
            approval-required <code>vina_docking</code> step before using this panel.
          </p>
        )}
        {detailsLoading && <p className="mdock-muted">Loading the selected run and artifact manifest…</p>}
        {!detailsLoading && run && dockingSteps.length === 0 && (
          <p className="mdock-empty">
            This run has no <code>vina_docking</code> step. Select a run whose saved plan includes
            the existing Vina operation.
          </p>
        )}
        {!detailsLoading && activeStep && (
          <div className="mdock-step-summary">
            <div className="mdock-step-summary-heading">
              <strong>{activeStep.title}</strong>
              <span className={"mdock-status mdock-status-" + statusTone(activeStep.status)}>
                {prettyStatus(activeStep.status)}
              </span>
            </div>
            <p>{activeStep.objective}</p>
            {activeStep.approval_reason && (
              <p className="mdock-muted">Approval reason: {activeStep.approval_reason}</p>
            )}
            <details>
              <summary>Review the saved method</summary>
              <p>{activeStep.method}</p>
            </details>
            {activeStep.error_message && (
              <p className="mdock-inline-error">Last execution error: {activeStep.error_message}</p>
            )}
          </div>
        )}
      </section>

      {activeStep && (
        <>
          <section className="mdock-card" aria-labelledby="mdock-inputs-heading">
            <div className="mdock-section-heading">
              <div>
                <p className="mdock-eyebrow">INPUTS</p>
                <h3 id="mdock-inputs-heading">Prepared PDBQT files</h3>
              </div>
              <span className="mdock-limit-chip">100 MB each · PDBQT only</span>
            </div>
            <p className="mdock-help">
              Upload distinct, already-prepared receptor and ligand files. This feature does not
              prepare structures, add hydrogens, assign charges, convert formats, or predict a binding site.
            </p>

            <div className="mdock-file-grid">
              <label className="mdock-file-control">
                <span>Receptor file</span>
                <input
                  type="file"
                  accept=".pdbqt"
                  onChange={onReceptorChange}
                  disabled={executionBusy}
                  aria-label="Upload receptor PDBQT"
                />
                <small>Protein receptor · .pdbqt</small>
              </label>
              <label className="mdock-file-control">
                <span>Ligand file</span>
                <input
                  type="file"
                  accept=".pdbqt"
                  onChange={onLigandChange}
                  disabled={executionBusy}
                  aria-label="Upload ligand PDBQT"
                />
                <small>Prepared ligand · .pdbqt</small>
              </label>
            </div>

            {(fileErrors.length > 0 || previewErrors.length > 0) && (
              <ul className="mdock-validation-list">
                {[...fileErrors, ...previewErrors].map((item) => <li key={item}>{item}</li>)}
              </ul>
            )}

            <div className="mdock-preview-grid">
              <PreviewCard label="Receptor inspection" file={receptorFile} preview={receptorPreview} />
              <PreviewCard label="Ligand inspection" file={ligandFile} preview={ligandPreview} />
            </div>
            <p className="mdock-muted">
              The local preview reads at most 2 MiB per file and reports basic records, residue
              identifiers and AutoDock atom types. It is not a complete chemistry or validity check.
            </p>
          </section>

          <section className="mdock-card" aria-labelledby="mdock-grid-heading">
            <div className="mdock-section-heading">
              <div>
                <p className="mdock-eyebrow">SEARCH SPACE</p>
                <h3 id="mdock-grid-heading">Binding-box geometry</h3>
              </div>
            </div>
            <p className="mdock-help">
              Enter the center and box dimensions in Ångström from a reviewed binding-site
              hypothesis. The starting values are placeholders; verify them for your structures.
            </p>
            <div className="mdock-parameter-group">
              <h4>Center (Å)</h4>
              <div className="mdock-number-grid">
                <label className="mdock-field"><span>Center X</span><input type="number" min="-500" max="500" step="0.1" value={centerX} onChange={(event) => setCenterX(event.currentTarget.value)} disabled={executionBusy} /></label>
                <label className="mdock-field"><span>Center Y</span><input type="number" min="-500" max="500" step="0.1" value={centerY} onChange={(event) => setCenterY(event.currentTarget.value)} disabled={executionBusy} /></label>
                <label className="mdock-field"><span>Center Z</span><input type="number" min="-500" max="500" step="0.1" value={centerZ} onChange={(event) => setCenterZ(event.currentTarget.value)} disabled={executionBusy} /></label>
              </div>
            </div>
            <div className="mdock-parameter-group">
              <h4>Dimensions (Å)</h4>
              <div className="mdock-number-grid">
                <label className="mdock-field"><span>Size X · 5–60</span><input type="number" min="5" max="60" step="0.1" value={sizeX} onChange={(event) => setSizeX(event.currentTarget.value)} disabled={executionBusy} /></label>
                <label className="mdock-field"><span>Size Y · 5–60</span><input type="number" min="5" max="60" step="0.1" value={sizeY} onChange={(event) => setSizeY(event.currentTarget.value)} disabled={executionBusy} /></label>
                <label className="mdock-field"><span>Size Z · 5–60</span><input type="number" min="5" max="60" step="0.1" value={sizeZ} onChange={(event) => setSizeZ(event.currentTarget.value)} disabled={executionBusy} /></label>
              </div>
            </div>

            <div className="mdock-parameter-group">
              <h4>Execution limits</h4>
              <div className="mdock-number-grid mdock-number-grid-settings">
                <label className="mdock-field"><span>Exhaustiveness · 1–64</span><input type="number" min="1" max="64" step="1" value={exhaustiveness} onChange={(event) => setExhaustiveness(event.currentTarget.value)} disabled={executionBusy} /></label>
                <label className="mdock-field"><span>Maximum modes · 1–20</span><input type="number" min="1" max="20" step="1" value={numModes} onChange={(event) => setNumModes(event.currentTarget.value)} disabled={executionBusy} /></label>
                <label className="mdock-field"><span>CPU cores · 1–4</span><input type="number" min="1" max="4" step="1" value={cpuCount} onChange={(event) => setCpuCount(event.currentTarget.value)} disabled={executionBusy} /></label>
                <label className="mdock-field"><span>Timeout · 30–3,600 s</span><input type="number" min="30" max="3600" step="1" value={timeoutSeconds} onChange={(event) => setTimeoutSeconds(event.currentTarget.value)} disabled={executionBusy} /></label>
              </div>
            </div>

            <label className="mdock-field mdock-justification">
              <span>Scientific justification · at least 50 characters</span>
              <textarea
                rows={4}
                maxLength={4000}
                value={justification}
                onChange={(event) => setJustification(event.currentTarget.value)}
                placeholder="Explain the biological rationale for docking this ligand to this receptor and the evidence used to choose the binding box."
                disabled={executionBusy}
              />
              <small>{justification.trim().length}/4,000 characters</small>
            </label>
            {parameterErrors.length > 0 && (
              <ul className="mdock-validation-list">
                {parameterErrors.map((item) => <li key={item}>{item}</li>)}
              </ul>
            )}
          </section>

          <section className="mdock-card" aria-labelledby="mdock-approval-heading">
            <div className="mdock-section-heading">
              <div>
                <p className="mdock-eyebrow">HUMAN CHECKPOINT</p>
                <h3 id="mdock-approval-heading">Approval before execution</h3>
              </div>
              <span className={"mdock-status mdock-status-" + statusTone(activeStep.approval_status)}>
                {prettyStatus(activeStep.approval_status)}
              </span>
            </div>
            <p className="mdock-help">
              Approval applies to the saved plan step. The execution endpoint independently checks
              the run and exact step before it starts; a UI state is not authorization.
            </p>

            {activeStep.approval_status === "pending" && (
              <>
                <label className="mdock-field">
                  <span>Approval rationale · at least 5 characters</span>
                  <textarea
                    rows={3}
                    value={approvalRationale}
                    onChange={(event) => setApprovalRationale(event.currentTarget.value)}
                    placeholder="State what you reviewed before approving or rejecting this step."
                    disabled={approvalBusy}
                  />
                </label>
                <div className="mdock-actions">
                  <button
                    type="button"
                    className="mdock-button mdock-button-primary"
                    onClick={() => void submitApproval("approve")}
                    disabled={approvalBusy || approvalRationale.trim().length < 5}
                  >
                    {approvalBusy ? "Saving decision…" : "Approve step"}
                  </button>
                  <button
                    type="button"
                    className="mdock-button mdock-button-subtle"
                    onClick={() => void submitApproval("reject")}
                    disabled={approvalBusy || approvalRationale.trim().length < 5}
                  >
                    Reject step
                  </button>
                </div>
              </>
            )}
            {activeStep.approval_status === "approved" && runApprovedButOtherStepsPending && (
              <p className="mdock-inline-warning">
                This step is approved, but the run still has other pending approval decisions.
                Resolve those decisions in the research workflow before execution.
              </p>
            )}
            {activeStep.approval_status === "rejected" && (
              <p className="mdock-inline-error">This step was rejected and cannot be executed.</p>
            )}
            {activeStep.approval_status === "not_required" && (
              <p className="mdock-inline-warning">
                This saved step is not marked as approval-required. Vina execution still requires
                an approved step, so this plan cannot be executed through the current endpoint.
              </p>
            )}
            {approvalReady && (
              <p className="mdock-inline-success">
                The saved run and this Vina step are approved. Input validation and execution
                constraints must still pass before the backend accepts the request.
              </p>
            )}
            <div className="mdock-approval-footnote">
              Run state: <strong>{run ? prettyStatus(run.status) : "not loaded"}</strong>
              <span>·</span>
              Step state: <strong>{prettyStatus(activeStep.status)}</strong>
            </div>
          </section>

          <section className="mdock-card mdock-execution-card" aria-labelledby="mdock-execution-heading">
            <div className="mdock-section-heading">
              <div>
                <p className="mdock-eyebrow">EXECUTION</p>
                <h3 id="mdock-execution-heading">Run AutoDock Vina</h3>
              </div>
              {executionBusy && <span className="mdock-live-indicator">Request active</span>}
            </div>

            <div className="mdock-runtime-note">
              The backend requires Docker, a SHA-256-pinned Vina image, bounded resources,
              a network-disabled container and an approved step. Docker readiness is checked
              by the backend when execution is requested.
            </div>

            <div className="mdock-actions mdock-execute-actions">
              <button
                type="button"
                className="mdock-button mdock-button-primary"
                onClick={() => void executeDocking()}
                disabled={!canExecute}
              >
                {executionBusy ? "Vina request running…" : "Execute approved docking"}
              </button>
              {!approvalReady && (
                <span className="mdock-muted">Execution is locked until the exact run and step are approved.</span>
              )}
              {approvalReady && !inputsReady && (
                <span className="mdock-muted">Choose and inspect two valid PDBQT inputs before execution.</span>
              )}
            </div>

            {executionBusy && (
              <p className="mdock-running" role="status" aria-live="polite">
                The backend request is active. Status is refreshed from the persisted run; no
                percentage or estimated completion is fabricated.
              </p>
            )}
            {error && <div className="mdock-alert mdock-alert-error" role="alert">{error}</div>}
            {success && <div className="mdock-alert mdock-alert-success" role="status">{success}</div>}
            {activeStep.status === "failed" && activeStep.error_message && (
              <div className="mdock-alert mdock-alert-error" role="alert">
                Persisted step failure: {activeStep.error_message}
              </div>
            )}
            {activeStep.status === "running" && !executionBusy && (
              <p className="mdock-running">The persisted research step is running on the backend.</p>
            )}
            {activeStep.status === "completed" && (
              <div className="mdock-results">
                <div className="mdock-results-heading">
                  <div>
                    <p className="mdock-eyebrow">PERSISTED RESULT</p>
                    <h4>Docking output</h4>
                  </div>
                  <span className="mdock-status mdock-status-success">completed</span>
                </div>
                <div className="mdock-score">
                  <span>Best Vina score</span>
                  <strong>{bestScore === null || bestScore === undefined ? "Not reported" : valueAsText(bestScore) + " kcal/mol"}</strong>
                  <small>Computational scoring function output; not measured affinity.</small>
                </div>
                <div className="mdock-result-meta">
                  <div><span>Elapsed time</span><strong>{elapsed === undefined ? "—" : valueAsText(elapsed) + " s"}</strong></div>
                  <div><span>Container image</span><strong className="mdock-mono">{valueAsText(containerImage)}</strong></div>
                </div>
                <h4 className="mdock-artifacts-heading">Pose, log and input artifacts</h4>
                {stepArtifacts.length === 0 ? (
                  <p className="mdock-muted">No artifact records were returned for this step.</p>
                ) : (
                  <div className="mdock-artifact-list">
                    {stepArtifacts.map((artifact) => (
                      <ArtifactCard key={artifact.artifact_id} runId={activeStep.run_id} artifact={artifact} />
                    ))}
                  </div>
                )}
                <p className="mdock-science-caveat">
                  Docking scores are hypothesis-generating. They do not establish binding,
                  target engagement, selectivity, or biological/therapeutic efficacy.
                </p>
              </div>
            )}
          </section>
        </>
      )}

      <footer className="mdock-footer">
        Selected project scope is supplied by the host. Leaving this panel aborts its browser
        requests, but the existing synchronous Vina endpoint has no cancellation API; the
        container may continue after navigation. Re-open the run to inspect its persisted state.
        Input preparation is deliberately outside this plugin.
      </footer>
    </section>
  );
}
