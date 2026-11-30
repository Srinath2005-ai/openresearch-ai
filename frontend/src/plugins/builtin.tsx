import type { ComponentType } from "react";
import LiteraturePlugin from "./literature";
import ProteinAnalysisPlugin from "./protein-analysis";
import TranscriptomicsPlugin from "./transcriptomics";
import ReportGenerationPlugin from "./reports";
import MolecularDockingPlugin from "./molecular-docking";
import type { FrontendPlugin, PluginContributionProps } from "./types";

function LiteratureContribution({ project }: PluginContributionProps) {
  return <LiteraturePlugin researchId={project?.project_id ?? null} />;
}
function ProteinContribution({ project }: PluginContributionProps) {
  return <ProteinAnalysisPlugin researchId={project?.project_id ?? null} />;
}
function TranscriptomicsContribution({ project }: PluginContributionProps) {
  return <TranscriptomicsPlugin researchId={project?.project_id ?? null} />;
}
function ReportsContribution({ project }: PluginContributionProps) {
  return <ReportGenerationPlugin researchId={project?.project_id ?? null} />;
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
): FrontendPlugin {
  return {
    id,
    name,
    version: "0.1.0",
    description,
    contributions: [{ id: "project-overview", slot: "project.overview", component }],
  };
}

export const BUILT_IN_FRONTEND_PLUGINS: readonly FrontendPlugin[] = [
  descriptor("openresearch.literature_search", "Literature Search", "PubMed search and abstract retrieval", LiteratureContribution),
  descriptor("openresearch.protein_analysis", "Protein Analysis", "UniProt and AlphaFold", ProteinContribution),
  descriptor("openresearch.transcriptomics", "Transcriptomics", "GEO and transcriptomic analysis", TranscriptomicsContribution),
  descriptor("openresearch.report_generation", "Report Generation", "Traceable research reports", ReportsContribution),
  descriptor("openresearch.molecular_docking", "Molecular Docking", "Approval-gated AutoDock Vina", DockingContribution),
];
