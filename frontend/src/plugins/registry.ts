import { isPluginSlotId, PLUGIN_SLOTS, type PluginSlotId } from "./slots.ts";
import type {
  FrontendPlugin,
  PluginContribution,
  PluginLifecycleState,
  PluginRuntimeStatus,
} from "./types.ts";

/**
 * The only production plugin catalog. Add plugins here with explicit static
 * imports from their reviewed frontend feature folders. Do not derive imports
 * from API data, manifest paths, user input, or a runtime plugin identifier.
 *
 * Feature workstreams own their component folders and should submit a small
 * integration change that adds the reviewed module to this list.
 */
const BUILT_IN_FRONTEND_PLUGINS = [
  // Example for a future reviewed contribution:
  // voicePlugin, // imported statically from "./voice/index.ts"
] satisfies readonly FrontendPlugin[];

/**
 * Build and validate an immutable-by-contract registry from trusted code.
 * The returned map is exposed as ReadonlyMap so callers cannot mutate it in TS.
 */
export function createPluginRegistry(
  plugins: readonly FrontendPlugin[],
): ReadonlyMap<string, FrontendPlugin> {
  const registry = new Map<string, FrontendPlugin>();

  for (const plugin of plugins) {
    if (!/^[a-z0-9]+(?:[.-][a-z0-9]+)*$/.test(plugin.id)) {
      throw new Error(`Invalid frontend plugin id: ${plugin.id}`);
    }
    if (!plugin.name.trim() || !plugin.version.trim()) {
      throw new Error(`Plugin ${plugin.id} must define a name and version.`);
    }
    if (registry.has(plugin.id)) {
      throw new Error(`Duplicate frontend plugin id: ${plugin.id}`);
    }

    const contributionIds = new Set<string>();
    for (const contribution of plugin.contributions) {
      if (!contribution.id.trim() || contributionIds.has(contribution.id)) {
        throw new Error(
          `Plugin ${plugin.id} has an empty or duplicate contribution id: ${contribution.id}`,
        );
      }
      if (!isPluginSlotId(contribution.slot)) {
        // Runtime guard protects JS callers and incorrectly cast data too.
        throw new Error(
          `Plugin ${plugin.id} targets an unsupported slot: ${String(contribution.slot)}`,
        );
      }
      if (typeof contribution.component !== "function") {
        throw new Error(
          `Plugin ${plugin.id} contribution ${contribution.id} has no component.`,
        );
      }
      contributionIds.add(contribution.id);
    }

    registry.set(plugin.id, plugin);
  }

  return registry;
}

/** Compile-time allowlisted production registry. */
export const frontendPluginRegistry = createPluginRegistry(
  BUILT_IN_FRONTEND_PLUGINS,
);

export interface ResolvedPluginContribution {
  plugin: FrontendPlugin;
  contribution: PluginContribution;
  runtime: PluginRuntimeStatus;
  availability: "ready" | "blocked";
  reason?: string;
  displayState: PluginLifecycleState | "unavailable";
}

/** Return the approved slot's contributions in deterministic display order. */
export function getContributionsForSlot(
  slot: PluginSlotId,
  registry: ReadonlyMap<string, FrontendPlugin> = frontendPluginRegistry,
): Array<{ plugin: FrontendPlugin; contribution: PluginContribution }> {
  return Array.from(registry.values())
    .flatMap((plugin) =>
      plugin.contributions
        .filter((contribution) => contribution.slot === slot)
        .map((contribution) => ({ plugin, contribution })),
    )
    .sort(
      (left, right) =>
        (left.contribution.order ?? 0) - (right.contribution.order ?? 0) ||
        left.plugin.id.localeCompare(right.plugin.id) ||
        left.contribution.id.localeCompare(right.contribution.id),
    );
}

/** A contribution is renderable only when every backend gate is affirmative. */
export function isPluginReady(status: PluginRuntimeStatus): boolean {
  return (
    status.installed &&
    status.enabled &&
    status.compatible &&
    status.ready &&
    status.state === "enabled"
  );
}

export function getPluginBlockReason(status: PluginRuntimeStatus): string {
  if (!status.installed) return "This plugin is not installed.";
  if (status.state === "failed") {
    return status.message || "Plugin registration or its health check failed.";
  }
  if (status.state === "incompatible" || !status.compatible) {
    return status.message || "This plugin is incompatible with the current core API.";
  }
  if (status.state === "disabled" || !status.enabled) {
    return status.message || "This plugin is disabled for this installation or workspace.";
  }
  if (status.state === "unavailable" || !status.ready) {
    return status.message || "This plugin is installed but is not ready.";
  }
  if (status.state !== "enabled") {
    return status.message || `Plugin is ${status.state}; it is not active yet.`;
  }
  return status.message || "The backend has not marked this plugin as ready.";
}

/**
 * Resolve only catalogued contributions. Backend metadata can control lifecycle
 * gates, but it can never introduce a component or import path.
 */
export function resolvePluginContributions(
  slot: PluginSlotId,
  statuses: readonly PluginRuntimeStatus[],
  registry: ReadonlyMap<string, FrontendPlugin> = frontendPluginRegistry,
): ResolvedPluginContribution[] {
  const statusById = new Map(statuses.map((status) => [status.plugin_id, status]));

  return getContributionsForSlot(slot, registry).flatMap(
    ({ plugin, contribution }) => {
      const runtime = statusById.get(plugin.id);
      if (!runtime || !runtime.installed) return [];

      const ready = isPluginReady(runtime);
      return [
        {
          plugin,
          contribution,
          runtime,
          availability: ready ? "ready" : "blocked",
          reason: ready ? undefined : getPluginBlockReason(runtime),
          displayState: runtime.state,
        },
      ];
    },
  );
}

export { PLUGIN_SLOTS };
