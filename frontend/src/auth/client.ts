/**
 * Local-only transport for the controlled development identity.
 *
 * Identity is established by the backend's explicit OPENRESEARCH_DEV_IDENTITY_ENABLED
 * setting and loopback-client check. The browser never supplies a user ID, role,
 * workspace membership, or project owner. Replace this adapter with the OIDC
 * transport in the separately scheduled authentication phase.
 */
declare global {
  // Compatibility hook used by the legacy docking API module.
  var __openresearchAuthenticatedFetch:
    | ((input: RequestInfo | URL, init?: RequestInit) => Promise<Response>)
    | undefined;
}

export async function authenticatedFetch(
  input: RequestInfo | URL,
  init: RequestInit = {},
): Promise<Response> {
  if (!import.meta.env.DEV || import.meta.env.VITE_OPENRESEARCH_LOCAL_DEV_IDENTITY !== "true") {
    throw new Error(
      "The local development transport is disabled. Use the configured development Vite server.",
    );
  }
  return fetch(input, {
    ...init,
    credentials: "same-origin",
  });
}

globalThis.__openresearchAuthenticatedFetch = authenticatedFetch;

/** Download a protected artifact through the same-origin development transport. */
export async function downloadAuthenticatedFile(path: string, filename: string): Promise<void> {
  const response = await authenticatedFetch(path);
  if (!response.ok) {
    let detail = `Artifact download failed (${response.status}).`;
    try {
      const payload: unknown = await response.json();
      if (payload && typeof payload === "object" && "detail" in payload) {
        detail = String(payload.detail);
      }
    } catch {
      // Keep the status-based error.
    }
    throw new Error(detail);
  }
  const objectUrl = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  link.style.display = "none";
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
}
