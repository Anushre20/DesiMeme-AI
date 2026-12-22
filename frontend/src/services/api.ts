import type { GenerateRequest, GenerateResponse } from "../types";

/**
 * Backend base URL - centralized, read from Vite's environment only.
 *
 * Local development (frontend/.env, gitignored):
 *   VITE_API_BASE_URL=http://localhost:8000
 * Production (hosting environment, e.g. Vercel project settings):
 *   VITE_API_BASE_URL=https://desimeme-ai-backend.onrender.com
 *
 * Deliberately NO hardcoded localhost fallback: a missing value is reported
 * loudly (console + app error UI) instead of silently calling the wrong server.
 */
const rawBaseUrl = import.meta.env.VITE_API_BASE_URL;
// Trim whitespace and any trailing slashes so paths never get "//" doubled.
const API_BASE_URL =
  typeof rawBaseUrl === "string" ? rawBaseUrl.trim().replace(/\/+$/, "") : "";

const CONFIG_ERROR =
  "VITE_API_BASE_URL is not configured. Set it to http://localhost:8000 for local dev " +
  "(frontend/.env), or to your deployed backend URL " +
  "(e.g. https://desimeme-ai-backend.onrender.com) in your hosting environment, then rebuild.";

if (!API_BASE_URL) {
  // Logged immediately so the misconfiguration is visible before any request.
  console.error(`[desimeme] ${CONFIG_ERROR}`);
}

/**
 * Client-side timeouts. The backend bounds its own Gemini work (per-attempt
 * timeout + limited retries); these AbortController limits guarantee the UI
 * never spins forever even if the network or host hangs.
 *
 * - Generate: backend worst case is well under this for normal operation.
 * - Cutout: first-ever request on a cold host also downloads the ~4 MB model.
 */
const GENERATE_TIMEOUT_MS = 60_000;
const CUTOUT_TIMEOUT_MS = 90_000;

/** Build an absolute backend URL for an API path such as "/api/generate". */
function apiUrl(path: string): string {
  if (!API_BASE_URL) {
    // Thrown so the existing error UI shows the configuration problem.
    throw new Error(CONFIG_ERROR);
  }
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

/**
 * fetch with an abort timeout, mapping low-level failures to messages a
 * user can act on (never leaking URLs, keys or server internals).
 */
async function fetchWithTimeout(
  url: string,
  init: RequestInit,
  timeoutMs: number
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...init, signal: controller.signal });
  } catch (err) {
    if (controller.signal.aborted) {
      throw new Error(
        "The server is taking too long to respond. It may be waking up or busy - please try again."
      );
    }
    // TypeError "Failed to fetch" = network-level failure: backend down,
    // CORS blocked, or host still cold-starting.
    if (err instanceof TypeError) {
      throw new Error(
        "Could not reach the server right now. It may be restarting or still waking up - please try again in a moment."
      );
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

/** Turn a non-OK response into a user-friendly Error (backend detail first). */
async function httpError(response: Response, fallback: string): Promise<Error> {
  const detail = await response
    .json()
    .then((data) =>
      typeof data?.detail === "string" && data.detail.trim() ? data.detail : null
    )
    .catch(() => null);
  if (detail) return new Error(detail);
  if (response.status >= 500) {
    return new Error(
      "The server had a problem handling this request. Please try again in a moment."
    );
  }
  return new Error(fallback);
}

export async function generateContent(
  payload: GenerateRequest
): Promise<GenerateResponse> {
  const response = await fetchWithTimeout(
    apiUrl("/api/generate"),
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
    GENERATE_TIMEOUT_MS
  );

  if (!response.ok) {
    throw await httpError(response, "Something went wrong. Please try again.");
  }

  return response.json();
}

/** Ask the backend to remove an image's background; returns an RGBA PNG blob. */
export async function removeBackground(file: File): Promise<Blob> {
  const form = new FormData();
  form.append("file", file);

  const response = await fetchWithTimeout(
    apiUrl("/api/sticker/cutout"),
    { method: "POST", body: form },
    CUTOUT_TIMEOUT_MS
  );

  if (!response.ok) {
    throw await httpError(
      response,
      "Background removal failed. Please try another image."
    );
  }

  return response.blob();
}
