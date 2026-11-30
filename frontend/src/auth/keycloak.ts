import Keycloak from "keycloak-js";

declare global {
  var __openresearchAuthenticatedFetch: typeof authenticatedFetch | undefined;
}

const url = import.meta.env.VITE_KEYCLOAK_URL?.trim();
const realm = import.meta.env.VITE_KEYCLOAK_REALM?.trim();
const clientId = import.meta.env.VITE_KEYCLOAK_CLIENT_ID?.trim();

export const keycloak = url && realm && clientId
  ? new Keycloak({ url, realm, clientId })
  : null;

let initialization: Promise<boolean> | null = null;

export function initializeKeycloak(): Promise<boolean> {
  if (!keycloak) return Promise.resolve(false);
  if (!initialization) {
    initialization = keycloak.init({
      onLoad: "login-required",
      pkceMethod: "S256",
      checkLoginIframe: false,
      responseMode: "query",
    });
  }
  return initialization;
}

/** Attach a refreshed Keycloak bearer token to same-origin API requests. */
export async function authenticatedFetch(
  input: RequestInfo | URL,
  init: RequestInit = {},
): Promise<Response> {
  if (!keycloak || !keycloak.authenticated) {
    throw new Error("Sign in through the configured Keycloak realm to continue.");
  }
  await keycloak.updateToken(30);
  const token = keycloak.token;
  if (!token) throw new Error("Keycloak did not return an access token.");
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${token}`);
  return fetch(input, {
    ...init,
    headers,
    credentials: "same-origin",
  });
}


globalThis.__openresearchAuthenticatedFetch = authenticatedFetch;


/** Download a protected artifact without exposing the bearer token in a URL. */
export async function downloadAuthenticatedFile(path: string, filename: string): Promise<void> {
  const response = await authenticatedFetch(path);
  if (!response.ok) {
    throw new Error(`Artifact download failed (${response.status}).`);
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
