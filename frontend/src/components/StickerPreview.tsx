import { useEffect, useRef, useState } from "react";
import { Download } from "lucide-react";
import { drawSticker, downloadPng, waitForFonts } from "../lib/canvasRenderer";

interface Props {
  text: string;
  emoji: string;
}

export default function StickerPreview({ text, emoji }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  // Redraw whenever the generated phrase or expression changes.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        await waitForFonts();
        if (cancelled || !canvasRef.current) return;
        drawSticker({ canvas: canvasRef.current, text, emoji });
        setError("");
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not render the sticker.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [text, emoji]);

  const handleDownload = async () => {
    if (!canvasRef.current) return;
    setSaving(true);
    setError("");
    try {
      await downloadPng(canvasRef.current, `desimeme-sticker-${Date.now()}.png`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed. Please try again.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="preview-box">
      <div className="preview-head">
        <h4>Sticker preview</h4>
        <span className="hint">Die-cut PNG with a transparent background</span>
      </div>
      {/* Checkerboard is CSS only - the exported PNG has real alpha transparency. */}
      <div className="sticker-canvas-wrap">
        <canvas
          ref={canvasRef}
          className="sticker-canvas"
          aria-label="Sticker preview with transparent background"
        />
      </div>
      {error && (
        <p className="preview-error" role="alert">
          {error}
        </p>
      )}
      <div className="preview-actions">
        <button type="button" className="generate-btn" onClick={handleDownload} disabled={saving}>
          <Download size={16} /> {saving ? "Preparing…" : "Download Sticker"}
        </button>
      </div>
    </div>
  );
}
