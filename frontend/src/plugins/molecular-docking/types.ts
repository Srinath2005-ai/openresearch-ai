export type RunStatus =
  | "draft"
  | "awaiting_approval"
  | "approved"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export type StepStatus =
  | "pending"
  | "awaiting_approval"
  | "approved"
  | "running"
  | "completed"
  | "failed"
  | "skipped";

export type ApprovalStatus = "not_required" | "pending" | "approved" | "rejected";

export interface ResearchStepRecord {
  step_id: string;
  run_id: string;
  ordinal: number;
  key: string;
  title: string;
  objective: string;
  method: string;
  status: StepStatus;
  approval_status: ApprovalStatus;
  approval_reason: string | null;
  execution_operation: string | null;
  input_manifest: Record<string, unknown>;
  output_manifest: Record<string, unknown>;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface ResearchRunRecord {
  run_id: string;
  research_id: string;
  title: string;
  status: RunStatus;
  request: {
    question: string;
    discipline?: string | null;
    context?: string | null;
    constraints?: string[];
  };
  steps: ResearchStepRecord[];
  created_at: string;
  updated_at: string;
}

export interface RunArtifactRecord {
  artifact_id: string;
  run_id: string;
  step_id: string | null;
  kind: string;
  name: string;
  relative_path: string;
  media_type: string;
  size_bytes: number;
  sha256: string;
  provenance: Record<string, unknown>;
  created_at: string;
}

export interface DockingRequest {
  justification: string;
  receptor_filename: string;
  ligand_filename: string;
  center_x: number;
  center_y: number;
  center_z: number;
  size_x: number;
  size_y: number;
  size_z: number;
  exhaustiveness: number;
  num_modes: number;
  cpu_count: number;
  timeout_seconds: number;
}

export interface PdbqtPreview {
  atomCount: number;
  residueCount: number;
  atomTypes: string[];
  malformedCoordinateCount: number;
  previewTruncated: boolean;
}
