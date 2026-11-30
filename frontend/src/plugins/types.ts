import type { ComponentType, ReactNode } from "react";
import type { PluginSlotId } from "./slots.ts";

/** Backend lifecycle states. These values are not inferred by the frontend. */
export type PluginLifecycleState =
  | "discovered"
  | "validated"
  | "enabled"
  | "disabled"
  | "unavailable"
  | "failed"
  | "incompatible";

export type PluginHostPhase = "loading" | "ready" | "error";

/** Project/workspace scope supplied by the core application to every plugin. */
export interface PluginProjectScope {
  project_id: string;
  workspace_id?: string;
}

/**
 * Read-only runtime facts reported by the backend plugin registry.
 * `state`, `enabled`, `compatible`, and `ready` are all backend-owned.
 */
export interface PluginRuntimeStatus {
  plugin_id: string;
  installed: boolean;
  enabled: boolean;
  compatible: boolean;
  ready: boolean;
  state: PluginLifecycleState;
  version?: string | null;
  /** Safe, user-facing explanation; never include tracebacks or secret values. */
  message?: string | null;
  capabilities?: readonly string[];
}

/** Status list as returned by the core plugin-status endpoint. */
export interface PluginRuntimeSnapshot {
  plugins: readonly PluginRuntimeStatus[];
  core_version?: string;
  generated_at?: string;
}

/** Application-owned loading/error state around the backend snapshot request. */
export interface PluginHostState {
  phase: PluginHostPhase;
  statuses: readonly PluginRuntimeStatus[];
  errorMessage?: string;
}

export interface FrontendPluginDescriptor {
  id: string;
  name: string;
  version: string;
  description?: string;
}

/** Props shared by every statically compiled plugin contribution. */
export interface PluginContributionProps {
  project: PluginProjectScope | null;
  plugin: FrontendPluginDescriptor;
  runtime: PluginRuntimeStatus;
}

export interface PluginContribution {
  /** Stable identifier unique within the owning plugin. */
  id: string;
  slot: PluginSlotId;
  component: ComponentType<PluginContributionProps>;
  /** Lower values render first; ties are resolved deterministically. */
  order?: number;
}

/**
 * A frontend plugin is trusted code compiled into the application and explicitly
 * imported by the allowlisted registry. It is never loaded from backend metadata.
 */
export interface FrontendPlugin extends FrontendPluginDescriptor {
  contributions: readonly PluginContribution[];
}

export interface PluginHostContextValue {
  state: PluginHostState;
  project: PluginProjectScope | null;
}

export interface PluginHostProps extends PluginHostContextValue {
  children?: ReactNode;
}

export interface PluginSlotProps {
  name: PluginSlotId;
  emptyMessage?: string;
}
