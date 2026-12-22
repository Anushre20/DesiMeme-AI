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

/** Build an absolute backend URL for an API path such as "/api/generate". */
function apiUrl(path: string): string {
  if (!API_BASE_URL) {
    // Thrown so the existing error UI shows the configuration problem.
    throw new Error(CONFIG_ERROR);
  }
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

export async function generateContent(
  payload: GenerateRequest
): Promise<GenerateResponse> {
  const response = await fetch(apiUrl("/api/generate"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => null);
    throw new Error(errorData?.detail || "Something went wrong. Please try again.");
  }

  return response.json();
}

/** Ask the backend to remove an image's background; returns an RGBA PNG blob. */
export async function removeBackground(file: File): Promise<Blob> {
  const form = new FormData();
  form.append("file", file);

  const response = await fetch(apiUrl("/api/sticker/cutout"), {
    method: "POST",
    body: form,
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => null);
    throw new Error(errorData?.detail || "Background removal failed. Please try another image.");
  }

  return response.blob();
}
