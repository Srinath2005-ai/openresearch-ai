import assert from "node:assert/strict";
import test from "node:test";
import { createElement, type ComponentType } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { PluginHost } from "../PluginHost.ts";
import {
  PluginContributionRenderer,
  PluginSlot,
} from "../PluginSlot.ts";
import { frontendPluginRegistry } from "../../../plugins/registry.ts";
import type {
  FrontendPlugin,
  PluginContributionProps,
  PluginHostState,
  PluginProjectScope,
  PluginRuntimeStatus,
} from "../../../plugins/types.ts";
import type { ResolvedPluginContribution } from "../../../plugins/registry.ts";

const samplePanel: ComponentType<PluginContributionProps> = ({ project, plugin }) =>
  createElement(
    "article",
    { "data-testid": "sample-panel", "data-project": project?.project_id },
    `${plugin.name} contribution`,
  );

const plugin: FrontendPlugin = {
  id: "openresearch.sample",
  name: "Sample plugin",
  version: "1.0.0",
  contributions: [
    { id: "panel", slot: "project.overview", component: samplePanel },
  ],
};

function runtime(
  overrides: Partial<PluginRuntimeStatus> = {},
): PluginRuntimeStatus {
  return {
    plugin_id: plugin.id,
    installed: true,
    enabled: true,
    compatible: true,
    ready: true,
    state: "enabled",
    ...overrides,
  };
}

function hostMarkup(state: PluginHostState, name: "project.overview" | "settings.plugins" = "project.overview") {
  return renderToStaticMarkup(
    createElement(
      PluginHost,
      {
        state,
        project: { project_id: "case-123" } satisfies PluginProjectScope,
      },
      createElement(PluginSlot, { name }),
    ),
  );
}

test("PluginSlot renders a loading state", () => {
  const html = hostMarkup({ phase: "loading", statuses: [] });
  assert.match(html, /Loading plugin availability/);
  assert.match(html, /role="status"/);
});

test("PluginSlot renders API errors without crashing the host", () => {
  const html = hostMarkup({
    phase: "error",
    statuses: [],
    errorMessage: "Plugin status service is temporarily unavailable.",
  });
  assert.match(html, /role="alert"/);
  assert.match(html, /temporarily unavailable/);
});

test("PluginSlot renders a truthful empty state", () => {
  const html = hostMarkup({ phase: "ready", statuses: [] });
  assert.match(html, /No plugin contributions are available/);
});

test("settings slot reports installed backend plugins without frontend allowlist entries", () => {
  const html = hostMarkup(
    {
      phase: "ready",
      statuses: [runtime({ state: "disabled", enabled: false, ready: false })],
    },
    "settings.plugins",
  );
  assert.match(html, /openresearch.sample/);
  assert.match(html, /no frontend module in this build/);
  assert.match(html, /data-plugin-state="disabled"/);
});

test("PluginSlot mounts a statically allowlisted contribution when every backend gate is true", () => {
  // Test-only fixture injection. Production code receives the registry only from
  // the static allowlist in registry.ts; backend data never reaches this map.
  const catalog = frontendPluginRegistry as Map<string, FrontendPlugin>;
  catalog.set(plugin.id, plugin);
  try {
    const html = hostMarkup({ phase: "ready", statuses: [runtime()] });
    assert.match(html, /data-testid="sample-panel"/);
    assert.match(html, /data-project="case-123"/);
  } finally {
    catalog.delete(plugin.id);
  }
});

test("PluginSlot renders disabled and failed states without mounting the contribution", () => {
  const catalog = frontendPluginRegistry as Map<string, FrontendPlugin>;
  catalog.set(plugin.id, plugin);
  try {
    const disabled = hostMarkup({
      phase: "ready",
      statuses: [runtime({ enabled: false, ready: false, state: "disabled" })],
    });
    assert.match(disabled, /Sample plugin — Disabled/);
    assert.doesNotMatch(disabled, /sample-panel/);

    const failed = hostMarkup({
      phase: "ready",
      statuses: [runtime({ ready: false, state: "failed", message: "Registration failed." })],
    });
    assert.match(failed, /Sample plugin — Failed/);
    assert.match(failed, /role="alert"/);
    assert.doesNotMatch(failed, /sample-panel/);
  } finally {
    catalog.delete(plugin.id);
  }
});

test("ready sample contribution receives the core-selected project", () => {
  const entry: ResolvedPluginContribution = {
    plugin,
    contribution: plugin.contributions[0],
    runtime: runtime(),
    availability: "ready",
    displayState: "enabled",
  };
  const html = renderToStaticMarkup(
    createElement(PluginContributionRenderer, {
      entry,
      project: { project_id: "case-123" },
    }),
  );
  assert.match(html, /data-testid="sample-panel"/);
  assert.match(html, /data-project="case-123"/);
  assert.match(html, /Sample plugin contribution/);
});

test("blocked sample contributions render status but never mount plugin code", () => {
  const entry: ResolvedPluginContribution = {
    plugin,
    contribution: plugin.contributions[0],
    runtime: runtime({ enabled: false, ready: false, state: "disabled" }),
    availability: "blocked",
    reason: "Disabled by workspace policy.",
    displayState: "disabled",
  };
  const html = renderToStaticMarkup(
    createElement(PluginContributionRenderer, {
      entry,
      project: { project_id: "case-123" },
    }),
  );
  assert.match(html, /Sample plugin — Disabled/);
  assert.match(html, /Disabled by workspace policy/);
  assert.doesNotMatch(html, /sample-panel/);
});
