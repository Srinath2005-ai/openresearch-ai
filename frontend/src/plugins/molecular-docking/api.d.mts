import type {
  RunArtifactRecord,
  DockingRequest,
  ResearchRunRecord,
} from "./types";

export interface ApiOptions {
  signal?: AbortSignal;
  fetchImpl?: typeof fetch;
  baseUrl?: string;
}

export class DockingApiError extends Error {
  status: number;
  detail: unknown;
  constructor(message: string, status: number, detail?: unknown);
}

export function getResearchRuns(
  researchId: string,
  options?: ApiOptions,
): Promise<ResearchRunRecord[]>;
export function getResearchRun(
  runId: string,
  options?: ApiOptions,
): Promise<ResearchRunRecord>;
export function getRunArtifacts(
  runId: string,
  options?: ApiOptions,
): Promise<RunArtifactRecord[]>;
export function decideStepApproval(
  runId: string,
  stepId: string,
  decision: "approve" | "reject",
  rationale: string,
  options?: ApiOptions,
): Promise<ResearchRunRecord>;
export function executeVinaDocking(
  runId: string,
  stepId: string,
  request: DockingRequest,
  receptorFile: File,
  ligandFile: File,
  options?: ApiOptions,
): Promise<Record<string, unknown>>;
