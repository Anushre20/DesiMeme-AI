/**
 * Universal sharing through the device's native share sheet (Web Share API).
 *
 * Shares the actual generated image *file* - never just a URL or text - so the
 * system sheet can offer WhatsApp, Instagram, Telegram, Gmail, Bluetooth and
 * every other app the device provides, and the user picks the contact inside
 * that app. Nothing is sent automatically: the user confirms in the sheet.
 */

export type ShareOutcome =
  /** The native share sheet opened and the user completed sharing. */
  | "shared"
  /** The user closed the share sheet - not an error, stay silent. */
  | "cancelled"
  /** No usable file sharing here - caller should point at the Download button. */
  | "unsupported";

export interface ShareDetails {
  /** File name with extension, e.g. "desimeme-sticker-3.png". */
  filename: string;
  /** Title shown by the share sheet where the platform displays one. */
  title: string;
  /** Optional accompanying text (e.g. the punchline). */
  text?: string;
}

type NavigatorWithShare = Navigator & {
  share?: (data: ShareData) => Promise<void>;
  canShare?: (data?: ShareData) => boolean;
};

/** Does this browser accept image files through navigator.share? */
export function canShareFiles(file: File): boolean {
  const nav = navigator as NavigatorWithShare;
  if (typeof nav.share !== "function" || typeof nav.canShare !== "function") return false;
  try {
    return nav.canShare({ files: [file] });
  } catch {
    return false;
  }
}

/**
 * Share a generated image blob via the native share interface.
 *
 * The blob is wrapped in a File with the MIME type implied by the filename
 * (PNG stays PNG - the alpha channel is untouched; nothing is re-encoded or
 * flattened). Call this directly from the button's click handler so the
 * browser's user-activation requirement is satisfied.
 */
export async function shareGeneratedImage(
  imageBlob: Blob,
  { filename, title, text }: ShareDetails
): Promise<ShareOutcome> {
  const nav = navigator as NavigatorWithShare;
  if (typeof nav.share !== "function") return "unsupported";

  const type = filename.toLowerCase().endsWith(".png")
    ? "image/png"
    : imageBlob.type || "application/octet-stream";
  const file = new File([imageBlob], filename, { type, lastModified: Date.now() });

  if (!canShareFiles(file)) return "unsupported";

  try {
    await nav.share(text ? { files: [file], title, text } : { files: [file], title });
    return "shared";
  } catch (err) {
    const name = (err as { name?: string } | null)?.name;
    // User dismissed the sheet: report it quietly, never as an error.
    if (name === "AbortError") return "cancelled";
    // Everything else (NotAllowedError, unsupported data, legacy browsers)
    // falls back to the existing Download button.
    return "unsupported";
  }
}
