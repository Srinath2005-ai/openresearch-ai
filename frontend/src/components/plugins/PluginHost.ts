import { createContext, createElement, useContext } from "react";
import type {
  PluginHostContextValue,
  PluginHostProps,
} from "../../plugins/types.ts";

const PluginHostContext = createContext<PluginHostContextValue | null>(null);

/**
 * Provides the application's active project and backend plugin lifecycle state
 * to every extension slot. It intentionally performs no network requests.
 */
export function PluginHost({
  state,
  project,
  children,
}: PluginHostProps) {
  return createElement(
    PluginHostContext.Provider,
    { value: { state, project } },
    children,
  );
}

/** Access host-owned scope/status from a plugin contribution or slot. */
export function usePluginHost(): PluginHostContextValue {
  const context = useContext(PluginHostContext);
  if (!context) {
    throw new Error("usePluginHost must be used within a PluginHost.");
  }
  return context;
}
