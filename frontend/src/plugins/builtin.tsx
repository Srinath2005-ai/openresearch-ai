import { useEffect, useState, type ComponentType } from "react";
import LiteraturePlugin from "./literature";
import ProteinAnalysisPlugin from "./protein-analysis";
import TranscriptomicsPlugin from "./transcriptomics";
import ReportGenerationPlugin from "./reports";
import MolecularDockingPlugin from "./molecular-docking";
import type { FrontendPlugin, PluginContributionProps } from "./types";
import type { PluginSlotId } from "./slots";
import { getResearchRuns } from "./molecular-docking/api.mjs";
import type { ResearchRunRecord } from "./molecular-docking/types";

function useProjectRuns(projectId: string | null) {
  const [runs, setRuns] = useState<ResearchRunRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setRuns([]);
    setError(null);
    if (!projectId) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();
    setLoading(true);
    getResearchRuns(projectId, { signal: controller.signal })
      .then((items) => {
        if (!controller.signal.aborted) setRuns(items);
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "Could not load research runs.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [projectId]);

  return { runs, loading, error };
}

function LiteratureContribution({ project }: PluginContributionProps) {
  return <LiteraturePlugin researchId={project?.project_id ?? null} />;
}

function ProteinContribution({ project }: PluginContributionProps) {
  const projectId = project?.project_id ?? null;
  const { runs, loading, error } = useProjectRuns(projectId);
  const [runId, setRunId] = useState("");
  const [stepId, setStepId] = useState("");

  useEffect(() => {
    setRunId(runs[0]?.run_id ?? "");
    setStepId("");
  }, [projectId, runs]);

  const run = runs.find((item) => item.run_id === runId) ?? null;
  const approvedSteps = run && (run.status === "approved" || run.status === "running")
    ? run.steps.filter((step) =>
      step.execution_operation === "alphafold_structure_download" &&
      step.approval_status === "approved" &&
      step.status === "approved"
    )
    : [];

  return (
    <section className="science-plugin">
      <div className="science-plugin__run-row">
        <label>Research run
          <select value={runId} onChange={(event) => { setRunId(event.target.value); setStepId(""); }}>
            <option value="">Select run</option>
            {runs.map((item) => <option key={item.run_id} value={item.run_id}>{item.title} · {item.status}</option>)}
          </select>
        </label>
        <label>Approved AlphaFold download step
          <select value={stepId} onChange={(event) => setStepId(event.target.value)}>
            <option value="">No approved step selected</option>
            {approvedSteps.map((step) => <option key={step.step_id} value={step.step_id}>{step.ordinal}. {step.title}</option>)}
          </select>
        </label>
        {loading && <span>Loading runs…</span>}
        {error && <span role="alert">{error}</span>}
      </div>
      <ProteinAnalysisPlugin researchId={projectId} runId={runId || null} stepId={stepId || null} />
    </section>
  );
}

function TranscriptomicsContribution({ project }: PluginContributionProps) {
  const [runs, setRuns] = useState<ResearchRunRecord[]>([]);
  const [runId, setRunId] = useState("");
  const [geoStepId, setGeoStepId] = useState("");
  const [deStepId, setDeStepId] = useState("");
  const [pathwayStepId, setPathwayStepId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setRuns([]);
    setRunId("");
    setGeoStepId("");
    setDeStepId("");
    setPathwayStepId("");
    setError(null);
    if (!project?.project_id) return;
    const controller = new AbortController();
    setLoading(true);
    getResearchRuns(project.project_id, { signal: controller.signal })
      .then((items) => {
        if (controller.signal.aborted) return;
        setRuns(items);
        setRunId(items[0]?.run_id ?? "");
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) setError(reason instanceof Error ? reason.message : "Could not load research runs.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [project?.project_id]);

  const run = runs.find((item) => item.run_id === runId) ?? null;
  const runAllowsExecution = run?.status === "approved" || run?.status === "running";
  const approvedStep = (operation: string, selectedId: string) =>
    runAllowsExecution ? run?.steps.find((step) =>
      step.step_id === selectedId &&
      step.execution_operation === operation &&
      step.approval_status === "approved" &&
      step.status === "approved"
    )?.step_id ?? "" : "";
  const geoSteps = runAllowsExecution ? run?.steps.filter((step) => step.execution_operation === "geo_series_matrix_download" && step.approval_status === "approved" && step.status === "approved") ?? [] : [];
  const deSteps = runAllowsExecution ? run?.steps.filter((step) => step.execution_operation === "differential_expression" && step.approval_status === "approved" && step.status === "approved") ?? [] : [];
  const pathwaySteps = runAllowsExecution ? run?.steps.filter((step) => step.execution_operation === "pathway_enrichment" && step.approval_status === "approved" && step.status === "approved") ?? [] : [];

  return (
    <section className="science-plugin">
      <div className="science-plugin__run-row">
        <label>Research run
          <select value={runId} onChange={(event) => { setRunId(event.target.value); setGeoStepId(""); setDeStepId(""); setPathwayStepId(""); }}>
            <option value="">Select run</option>
            {runs.map((item) => <option key={item.run_id} value={item.run_id}>{item.title} · {item.status}</option>)}
          </select>
        </label>
        {loading && <span>Loading runs…</span>}
        {error && <span role="alert">{error}</span>}
      </div>
      {run && (
        <div className="science-plugin__run-row">
          <label>Approved GEO download step
            <select value={approvedStep("geo_series_matrix_download", geoStepId)} onChange={(event) => setGeoStepId(event.target.value)}>
              <option value="">No approved step selected</option>
              {geoSteps.map((step) => <option key={step.step_id} value={step.step_id}>{step.ordinal}. {step.title}</option>)}
            </select>
          </label>
          <label>Approved differential-expression step
            <select value={approvedStep("differential_expression", deStepId)} onChange={(event) => setDeStepId(event.target.value)}>
              <option value="">No approved step selected</option>
              {deSteps.map((step) => <option key={step.step_id} value={step.step_id}>{step.ordinal}. {step.title}</option>)}
            </select>
          </label>
          <label>Approved pathway-enrichment step
            <select value={approvedStep("pathway_enrichment", pathwayStepId)} onChange={(event) => setPathwayStepId(event.target.value)}>
              <option value="">No approved step selected</option>
              {pathwaySteps.map((step) => <option key={step.step_id} value={step.step_id}>{step.ordinal}. {step.title}</option>)}
            </select>
          </label>
        </div>
      )}
      <TranscriptomicsPlugin
        researchId={project?.project_id ?? null}
        runId={runId || null}
        geoDownloadStepId={approvedStep("geo_series_matrix_download", geoStepId) || null}
        differentialExpressionStepId={approvedStep("differential_expression", deStepId) || null}
        pathwayEnrichmentStepId={approvedStep("pathway_enrichment", pathwayStepId) || null}
      />
    </section>
  );
}

function ReportsContribution({ project }: PluginContributionProps) {
  const projectId = project?.project_id ?? null;
  const { runs, loading, error } = useProjectRuns(projectId);
  const [runId, setRunId] = useState("");

  useEffect(() => {
    setRunId(runs[0]?.run_id ?? "");
  }, [projectId, runs]);

  return (
    <section className="science-plugin">
      <div className="science-plugin__run-row">
        <label>Research run
          <select value={runId} onChange={(event) => setRunId(event.target.value)}>
            <option value="">Select run</option>
            {runs.map((item) => <option key={item.run_id} value={item.run_id}>{item.title} · {item.status}</option>)}
          </select>
        </label>
        {loading && <span>Loading runs…</span>}
        {error && <span role="alert">{error}</span>}
      </div>
      <ReportGenerationPlugin researchId={projectId} runId={runId || null} />
    </section>
  );
}

function DockingContribution({ project }: PluginContributionProps) {
  if (!project) return <p>Select a research project to use molecular docking.</p>;
  return <MolecularDockingPlugin researchId={project.project_id} />;
}

function descriptor(
  id: string,
  name: string,
  description: string,
  component: ComponentType<PluginContributionProps>,
  slot: PluginSlotId = "project.overview",
): FrontendPlugin {
  return {
    id,
    name,
    version: "0.1.0",
    description,
    contributions: [{ id: slot, slot, component }],
  };
}

export const BUILT_IN_FRONTEND_PLUGINS: readonly FrontendPlugin[] = [
  descriptor("openresearch.literature-search", "Literature Search", "PubMed search and abstract retrieval", LiteratureContribution),
  descriptor("openresearch.protein-analysis", "Protein Analysis", "UniProt and AlphaFold", ProteinContribution),
  descriptor("openresearch.transcriptomics", "Transcriptomics", "GEO and transcriptomic analysis", TranscriptomicsContribution),
  descriptor("openresearch.report-generation", "Report Generation", "Traceable research reports", ReportsContribution),
  descriptor("openresearch.molecular-docking", "Molecular Docking", "Approval-gated AutoDock Vina", DockingContribution, "research.run.results"),
];
