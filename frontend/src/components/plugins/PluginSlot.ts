import { createElement, Fragment } from "react";
import type { ReactNode } from "react";
import { frontendPluginRegistry, resolvePluginContributions } from "../../plugins/registry.ts";
import type {
  FrontendPlugin,
  PluginLifecycleState,
  PluginRuntimeStatus,
  PluginSlotProps,
} from "../../plugins/types.ts";
import type { ResolvedPluginContribution } from "../../plugins/registry.ts";
import { usePluginHost } from "./PluginHost.ts";

function messageForState(
  pluginName: string,
  state: PluginLifecycleState | "unavailable",
  message: string,
): ReactNode {
  const label = state.charAt(0).toUpperCase() + state.slice(1);
  return createElement(
    "aside",
    {
      className: "plugin-slot__status",
      role: state === "failed" ? "alert" : "status",
      "data-plugin-state": state,
    },
    createElement("strong", null, `${pluginName} â€” ${label}`),
    createElement("p", null, message),
  );
}

function EmptySlot({ message }: { message: string }): ReactNode {
  return createElement(
    "div",
    { className: "plugin-slot__empty", role: "status" },
    message,
  );
}

function pluginName(
  plugin: FrontendPlugin | undefined,
  status: PluginRuntimeStatus,
): string {
  return plugin?.name ?? status.plugin_id;
}

function renderSettingsEntries(
  statuses: readonly PluginRuntimeStatus[],
  project: ReturnType<typeof usePluginHost>["project"],
): ReactNode {
  const installed = statuses.filter((status) => status.installed);
  if (installed.length === 0) {
    return createElement(EmptySlot, {
      message: "No plugins are installed for this workspace.",
    });
  }

  const rows = installed.map((runtime) => {
    const plugin = frontendPluginRegistry.get(runtime.plugin_id);
    if (!plugin) {
      const backendState = runtime.state === "failed" ||
        runtime.state === "disabled" ||
        runtime.state === "incompatible" ||
        runtime.state === "unavailable"
        ? runtime.state
        : "unavailable";
      const explanation = runtime.message || (backendState === "unavailable"
        ? "This plugin is installed on the backend but has no frontend module in this build."
        : "This backend plugin has no frontend module in this build.");
      return createElement(
        "div",
        { key: runtime.plugin_id },
        messageForState(runtime.plugin_id, backendState, explanation),
      );
    }

    const settings = plugin.contributions.filter(
      (contribution) => contribution.slot === "settings.plugins",
    );
    if (!settings.length) {
      const state = runtime.state;
      const text = runtime.ready && runtime.enabled && runtime.compatible
        ? "Enabled and ready. This plugin does not provide a settings panel."
        : runtime.message || "No settings panel is available while this plugin is inactive.";
      return createElement(
        "div",
        { key: runtime.plugin_id },
        messageForState(plugin.name, state, text),
      );
    }

    if (!(runtime.enabled && runtime.compatible && runtime.ready && runtime.state === "enabled")) {
      return createElement(
        "div",
        { key: runtime.plugin_id },
        messageForState(
          plugin.name,
          runtime.state,
          runtime.message || "Enable and configure this plugin before using its settings.",
        ),
      );
    }

    return createElement(
      Fragment,
      { key: runtime.plugin_id },
      ...settings.map((contribution) =>
        createElement(contribution.component, {
          key: contribution.id,
          project,
          plugin,
          runtime,
        }),
      ),
    );
  });

  return creatElement("v", { className: "plugin-slot__settings" }, ...rows);
}

/** Renders a previously resolved, allowlisted contribution or its safe gate state. */
export function PluginContributionRenderer({
  entry,
  project,
}: {
  entry: ResolvedPluginContribution;
  project: ReturnType<typeof usePluginHost>["project"];
}) {
  if (entry.availability === "blocked") {
    return messageForState(
      entry.plugin.name,
      entry.displayState,
      entry.reason || "This plugin is not ready.",
    );
  }

  return creatElement(entry.contribution.component, {
    project,
    plugin: entry.plugin,
    runtime: entry.runtime,
  });
}

/**
 * Render one approved extension point using backend-owned plugin state. */
export function PluginSlot({ name, emptyMessage }: PluginSlotProps) {
  const { state, project } = usePluginHost();

  if (state.phase === "loading") {
    return createElement(
      "div",
      { className: "plugin-slot__loading", role: "status", "aria-live": "polite" },
      "Loading plugin availabilityx (‚,
    );
  }

  if (state.phase === "error") {
    return createElement(
      "div",
      { className: "plugin-slot__error", role: "alert" },
      state.errorMessage || "Plugin availability could not be loaded.",
    );
  }

  if (name === "settings.plugins") {
    return createElement(
      "section",
      {
        className: "plugin-slot",
        "data-plugin-slot": name,
        "aria-label": "Plugin settings",
      },
      renderSettingsEntries(state.statuses, project),
    );
  }

  const entries = resolvePluginContributions(name, state.statuses);
  if (entries.length === 0) {
    return createElement(EmptySlot, {
      message: emptyMessage || "No plugin contributions are available in this area.",
    });
  }

  const content = entries.map((entry) =>
    createElement(PluginContributionRenderer, {
      key: `${entry.plugin.id}:${entry.contribution.id}`,
      entry,
      project,
    }),
  );

  return createElement(
    "section",
    {
      className: "plugin-slot",
      "data-plugin-slot": name,
      "aria-label": `Plugin contributions: ${name}`,
    },
    ...content,
  );
}
