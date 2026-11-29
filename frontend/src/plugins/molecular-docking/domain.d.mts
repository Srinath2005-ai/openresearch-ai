import type {
  DockingRequest,
  PdbqtPreview,
  ResearchRunRecord,
  ResearchStepRecord,
} from "./types";

export const MAX_INPUT_BYTES: number;
export const PREVIEW_BYTES: number;
export function validatePdbqtSelection(
  receptor: Pick<File, "name" | "size"> | null,
  ligand: Pick<File, "name" | "size"> | null,
): string[];
export function inspectPdbqtText(text: string): Omit<PdbqtPreview, "previewTruncated">;
export function validateDockingParameters(request: DockingRequest): string[];
export function canExecuteDocking(
  run: ResearchRunRecord | null,
  step: ResearchStepRecord | null,
): boolean;
