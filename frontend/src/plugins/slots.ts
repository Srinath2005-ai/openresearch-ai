/** Core-owned extension slots. Plugins may contribute only to these locations. */
export const PLUGIN_SLOTS = [
  "sidebar.tools",
  "project.overview",
  "research.plan.configuration",
  "research.run.results",
  "chat.composer.actions",
  "message.actions",
  "settings.plugins",
] as const;

export type PluginSlotId = (typeof PLUGIN_SLOTS)[number];

const pluginSlotSet: ReadonlySet<string> = new Set(PLUGIN_SLOTS);

export function isPluginSlotId(value: string): value is PluginSlotId {
  return pluginSlotSet.has(value);
}
