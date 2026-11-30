import Keycloak from "keycloak-js";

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
  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${keycloak.token}`);
  return fetch(input, {
    ...init,
    headers,
    credentials: "same-origin",
  });
}
