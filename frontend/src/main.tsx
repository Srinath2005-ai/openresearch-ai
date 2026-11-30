import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { initializeKeycloak } from "./auth/keycloak";
import "./styles.css";

const rootElement = document.getElementById("root");
if (!rootElement) {
  throw new Error("The React root element was not found.");
}

const root = createRoot(rootElement);
const authConfigured = Boolean(
  import.meta.env.VITE_KEYCLOAK_URL &&
  import.meta.env.VITE_KEYCLOAK_REALM &&
  import.meta.env.VITE_KEYCLOAK_CLIENT_ID,
);

if (!authConfigured) {
  root.render(
    <main className="auth-setup">
      <h1>Keycloak configuration required</h1>
      <p>Set VITE_KEYCLOAK_URL, VITE_KEYCLOAK_REALM and VITE_KEYCLOAK_CLIENT_ID, then restart the frontend.</p>
    </main>,
  );
} else {
  void initializeKeycloak()
    .then(() => {
      root.render(
        <StrictMode>
          <App />
        </StrictMode>,
      );
    })
    .catch(() => {
      root.render(
        <main className="auth-setup" role="alert">
          <h1>Keycloak sign-in failed</h1>
          <p>Check the realm URL, public SPA client, redirect URI and Keycloak availability.</p>
        </main>,
      );
    });
}
