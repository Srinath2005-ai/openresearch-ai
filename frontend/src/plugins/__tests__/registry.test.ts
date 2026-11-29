import assert from "node:assert/strict";
import test from "node:test";
import type { ComponentType } from "react";
import {
  createPluginRegistry,
  getPluginBlockReason,
  getContributionsForSlot,
  isPluginReady,
  resolvePluginContributions,
} from "../registry.ts";
import type {
  FrontendPlugin,
  PluginContributionProps,
  PluginRuntimeStatus,
} from "../types.ts";

const fixturePanel: ComponentType<PluginContributionProps> = () => null;

const samplePlugin: FrontendPlugin = {
  id: "openresearch.sample",
  name: "Sample research plugin",
  version: "1.0.0",
  contributions: [
    { id: "late", slot: "project.overview", order: 10, component: fixturePanel },
    { id: "first", slot: "project.overview", order: 1, component: fixturePanel },
    { id: "chat-action", slot: "chat.composer.actions", component: fixturePanel },
  ],
};

function status(
  overrides: Partial<PluginRuntimeStatus> = {},
): PluginRuntimeStatus {
  return {
    plugin_id: "openresearch.sample",
    installed: true,
    enabled: true,
    compatible: true,
    ready: true,
    state: "enabled",
    ...overrides,
  };
}

test("registry creates a catalog from trusted static plugin objects", () => {
  const registry = createPluginRegistry([samplePlugin]);
  assert.equal(registry.size, 1);
  assert.equal(registry.get(samplePlugin.id), samplePlugin);
});

test("registry rejects duplicate plugin identifiers", () => {
  assert.throws(
    () => createPluginRegistry([samplePlugin, samplePlugin]),
    /Duplicate frontend plugin id/,
  );
});

test("registry rejects malformed identifiers and duplicate contribution ids", () => {
  assert.throws(
    () => createPluginRegistry([{ ...samplePlugin, id: "../untrusted" }]),
    /Invalid frontend plugin id/,
  );
  assert.throws(
    () =>
      createPluginRegistry([
        {
          ...samplePlugin,
          contributions: [
            samplePlugin.contributions[0],
            samplePlugin.contributions[0],
          ],
        },
      ]),
    /duplicate contribution id/,
  );
});

test("registry rejects contributions outside the approved slot list", () => {
  const invalid = {
    ...samplePlugin,
    contributions: [
      { ...samplePlugin.contributions[0], slot: "admin.shell" as never },
    ],
  };
  assert.throws(() => createPluginRegistry([invalid]), /unsupported slot/);
});

test("slot contributions are ordered deterministically", () => {
  const registry = createPluginRegistry([samplePlugin]);
  assert.deepEqual(
    getContributionsForSlot("project.overview", registry).map(
      ({ contribution }) => contribution.id,
    ),
    ["first", "late"],
  );
});

test("backend must affirm every lifecycle gate before a component is ready", () => {
  assert.equal(isPluginReady(status()), true);
  assert.equal(isPluginReady(status({ installed: false })), false);
  assert.equal(isPluginReady(status({ enabled: false, state: "disabled" })), false);
  assert.equal(isPluginReady(status({ compatible: false, state: "incompatible" })), false);
  assert.equal(isPluginReady(status({ ready: false, state: "unavailable" })), false);
  assert.equal(isPluginReady(status({ state: "failed" })), false);
});

test("slot resolution skips missing and uninstalled plugins and preserves blocked state", () => {
  const registry = createPluginRegistry([samplePlugin]);
  const resolved = resolvePluginContributions(
    "project.overview",
    [
      status({ plugin_id: "openresearch.sample", enabled: false, ready: false, state: "disabled" }),
      status({ plugin_id: "openresearch.not-installed", installed: false }),
    ],
    registry,
  );

  assert.equal(resolved.length, 2);
  assert.ok(resolved.every((entry) => entry.availability === "blocked"));
  assert.equal(resolved[0].displayState, "disabled");
  assert.match(resolved[0].reason || "", /disabled/i);
});

test("blocked reasons distinguish unavailable, incompatible, disabled and failed", () => {
  assert.match(getPluginBlockReason(status({ state: "disabled", enabled: false, ready: false })), /disabled/i);
  assert.match(getPluginBlockReason(status({ state: "unavailable", ready: false })), /not ready/i);
  assert.match(getPluginBlockReason(status({ state: "incompatible", compatible: false })), /incompatible/i);
  assert.match(getPluginBlockReason(status({ state: "failed" })), /failed/i);
});
