import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./auth/client";
import "./styles.css";

const rootElement = document.getElementById("root");
if (!rootElement) {
  throw new Error("The React root element was not found.");
}

const root = createRoot(rootElement);
const localDevelopmentEnabled =
  import.meta.env.DEV &&
  import.meta.env.VITE_OPENRESEARCH_LOCAL_DEV_IDENTITY === "true";

if (!localDevelopmentEnabled) {
  root.render(
    <main className="auth-setup" role="alert">
      <h1>Local development mode is disabled</h1>
      <p>
        Start the Vite development server with VITE_OPENRESEARCH_LOCAL_DEV_IDENTITY=true.
        The backend must separately enable its loopback-only development identity.
      </p>
      <p>External identity-provider integration is deferred to a later phase.</p>
    </main>,
  );
} else {
  root.render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
