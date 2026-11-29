# React plugin host integration contract

The plugin host is deliberately passive. The main application owns fetching plugin
status, loading/error state, refresh behavior, and active project selection. The
host does not call the API or infer plugin lifecycle state.

## Backend status contract

Workstream 01 should expose a read-only status response. The proposed route is
`GET /api/v1/plugins`; the exact route remains an integration dependency until
the backend workstream publishes it.

The response should match `PluginRuntimeSnapshot` from
`frontend/src/plugins/types.ts`:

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
  capabilities?: readonly string[];
}
```

These are backend-owned facts. The frontend mounts a feature component only when
the matching record explicitly reports `installed`, `enabled`, `compatible`,
and `ready` as `true`, with `state === "enabled"`. A missing record or failed
status request never causes a component import. The optional `message` must be
safe for display and must not contain tracebacks, filesystem paths, credentials,
or other secrets.

## Minimal application integration

1. Add a typed API-client method that returns `Promise<PluginRuntimeSnapshot>`
   from the backend status endpoint. Keep the request and refresh behavior in
   `App`, not inside `PluginHost`.
2. Maintain a `PluginHostState` value in application state. Set
   `{ phase: "loading", statuses: [] }` while loading, `{ phase: "ready",
   statuses: snapshot.plugins }` after success, and `{ phase: "error",
   statuses: [], errorMessage }` after failure. Refresh when workspace/plugin
   configuration changes and after plugin configuration actions.
3. Pass the currently selected project from the core application. The existing
   `ResearchCase` type uses `research_id`, so map it to `project_id`; plugin
   components must not establish a competing active-project selection.
4. Wrap the relevant shell areas in one `PluginHost` and place a `PluginSlot`
   at each approved extension point.

```tsx
const [pluginState, setPluginState] = useState<PluginHostState>({
  phase: "loading",
  statuses: [],
});

// In the existing App data-loading effect:
// const snapshot = await getPluginStatus();
// setPluginState({ phase: "ready", statuses: snapshot.plugins });
// On failure:
// setPluginState({ phase: "error", statuses: [], errorMessage: message });

const projectScope = selectedCase
  ? { project_id: selectedCase.research_id }
  : null;

<PluginHost state={pluginState} project={projectScope}>
  {/* Place each slot at its corresponding shell location. */}
  <PluginSlot name="sidebar.tools" />
  <PluginSlot name="project.overview" />
  <PluginSlot name="research.plan.configuration" />
  <PluginSlot name="research.run.results" />
  <PluginSlot name="chat.composer.actions" />
  <PluginSlot name="message.actions" />
  <PluginSlot name="settings.plugins" />
</PluginHost>
```

The snippet shows the exact props; the seven slots belong in their corresponding
sidebar, project, research, chat, message, and settings areas rather than in one
shared visual container.

## Contribution and hook contract

A compiled feature module exports a `FrontendPlugin` descriptor and one or more
`PluginContribution` entries. Each contribution provides a stable ID, an
approved `PluginSlotId`, a React component, and an optional numeric display
order.

The component receives `PluginContributionProps`:

- `project: PluginProjectScope | null` — the active core-selected project scope;
- `plugin: FrontendPluginDescriptor` — compile-time plugin metadata;
- `runtime: PluginRuntimeStatus` — current backend lifecycle and capabilities.

A contribution may call `usePluginHost()` from
`frontend/src/components/plugins/PluginHost.ts` to read the same host context.
The hook throws when used outside `PluginHost`. Do not keep a second project
selection in plugin state. Feature API calls should use the plugin's namespaced
API routes and the supplied project scope; normal backend authorization remains
mandatory.

## Security and lifecycle boundary

- `frontendPluginRegistry` is the only production code allowlist. Entries must
  be added through explicit static imports from reviewed feature modules.
- Backend metadata controls whether an allowlisted component may render. It
  never supplies executable code, module paths, URLs, or import specifiers.
- Disabled, unavailable, incompatible, failed, or transitional plugins show a
  status message; their feature components are not mounted.
- The `settings.plugins` slot lists backend-installed plugins and identifies
  those that lack a frontend module in this application build.
- Frontend gates improve usability only. The backend must enforce identity,
  project permissions, plugin enablement, and tool approvals for every API call.

## Tests

After installing the existing frontend dependencies, run from `frontend/` on
Node 22.12 or newer:

```bash
node --experimental-strip-types --test \
  src/plugins/__tests__/registry.test.ts \
  src/components/plugins/__tests__/PluginSlot.test.ts
```
