import type { GenerateRequest, GenerateResponse } from "../types";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export async function generateContent(
  payload: GenerateRequest
): Promise<GenerateResponse> {
  const response = await fetch(`${API_BASE_URL}/api/generate`, {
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

  const response = await fetch(`${API_BASE_URL}/api/sticker/cutout`, {
    method: "POST",
    body: form,
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => null);
    throw new Error(errorData?.detail || "Background removal failed. Please try another image.");
  }

  return response.blob();
}
