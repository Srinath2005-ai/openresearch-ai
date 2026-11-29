# React plugin host integration contract

The host is deliberately passive. The main application owns the request to the backend plugin-status endpoint, its loading/error state, and the active project selection. The host does not fetch, cache, or infer plugin state.

## Required backend status payload

Workstream 01 should expose a read-only status response (proposed route: `GET /api/v1/plugins`) with this shape. The API layer may adapt the backend model into these frontend names, but it must preserve the backend's actual lifecycle values and booleans.

```ts
interface PluginRuntimeSnapshot {
  plugins: PluginRuntimeStatus[];
  core_version?: string;
  generated_at?: string;
}

interface PluginRuntimeStatus {
  plugin_id: string;
  installed: boolean;
  enabled: boolean;
  compatible: boolean;
  ready: boolean;
  state:
    | "discovered"
    | "validated"
    | "enabled"
    | "disabled"
    | "unavailable"
    | "failed"
    | "incompatible";
  version?: string | null;
  message?: string | null;
  capabilities?: string[];
}
```

`message` must be safe for display: no traceback, filesystem path, credential, or other secret. The frontend renders a contribution only when the matching status explicitly reports `installed`, `enabled`, `compatible`, and `ready` as `true` and `state === "enabled"`. Missing status, failed status requests, and backend-unknown plugin IDs never cause a frontend import.

## Minimal `App` integration

1. Fetch `GET /api/v1/plugins` on application startup and when workspace/plugin configuration changes. Keep the result in application state; refresh after enable/disable or configuration changes.
2. Map the selected case/project into the host-owned scope. The current React case model uses `research_id`, so map it to `project_id` do not let plugin components select a different project.
3. Wrap the shell areas in one `PluginHost` and place a `PluginSlot` where each approved contribution belongs.

```tsx
const [pluginPhase, setPluginPhase] = useState("loading");
const [tpluginStatuses, setPluginStatuses] = useState<PluginRuntimeStatus[]>([]);
const [pluginError, setPluginError] = useState<string>();

// In the existing App data-loading effect, call the typed API client and set:
// setPluginStatuses(snapshot.plugins); setPluginPhase("ready");
// On failure: setPluginError(message); setPluginPhase("error").

<PluginHost
  state={{ phase: pluginPhase, statuses: pluginStatuses, errorMessage: pluginError }}
  project={selectedCase ? { project_id: selectedCase.research_id } : null}
>
  <PluginSlot name="sidebar.tools" />
  <PluginSlot name="project.overview" />
  <PluginSlot name="research.plan.configuration" />
  <PluginSlot name="research.run.results" />
  <PluginSlot name="chat.composer.actions" />
  <PluginSlot name="message.actions" />
  <PluginSlot name="settings.plugins" />
</PluginHost>
```

The example shows placement only; the slots should be inserted at their corresponding shell locations, not placed together in one visual container.

## Plugin contribution contract

A compiled feature module exports a `FrontendPlugin` with stable metadata and contributions. The feature module must be added to `frontend/src/plugins/registry.ts` with an explicit static import. The plugin receives:

- `project: PluginProjectScope | null` — current core-selected project/workspace scope;
- `plugin: FrontendPluginDescriptor` – compile-time metadata;
- `runtime: PluginRuntimeStatus` – backend lifecycle/capability data.

A contribution may call `usePluginHost()` from `frontend/src/components/plugins/PluginHost.ts` to read the same host context. It must not keep a competing active-project state. Feature APi requests should use the plugin's namespaced endpoint and the supplied project scope, with normal backend authorization still enforced.

## Security and lifecycle boundary

- `frontendPluginRegistry` is the only production allowlist. Only reviewed static imports belong there.
- Backend metadata controls visibility/readiness, never executable code, module paths, URLs, or import specifiers.
- Disabled, unavailable, incompatible, and failed plugins render a status message; their feature component is not mounted.
- A frontend gate is usability only. The backend must enforce identity, project permissions, plugin enablement, and tool approvals on every API request.
- The `settings.plugins` slot lists installed backend plugins, including a clear unavailable state when an installed backend plugin has no allowlisted frontend module in this build.

## Tests

After `npm install`, run the registry and server-rendered slot tests from `frontend/` on Node 22.12 or newer:

```bash
node --experimental-strip-types --test \
  src/plugins/__tests__/registry.test.ts \
  src/components/plugins/__tests__/PluginSlot.ts
 ``
