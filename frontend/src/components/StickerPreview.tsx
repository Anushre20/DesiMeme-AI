import { useEffect, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import { Download, ImageUp, Loader2, Share2, X } from "lucide-react";
import {
  canvasToPngBlob,
  drawCutoutSticker,
  drawSticker,
  downloadPng,
  loadImage,
  waitForFonts,
} from "../lib/canvasRenderer";
import { shareGeneratedImage } from "../lib/shareImage";
import { removeBackground } from "../services/api";

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const ACCEPTED_TYPES = ["image/jpeg", "image/jpg", "image/png", "image/webp"];

interface Props {
  /** The currently selected punchline - drives preview AND download text. */
  text: string;
  emoji: string;
  /** 1-based punchline number, used in the download filename. */
  index: number;
}

export default function StickerPreview({ text, emoji, index }: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [originalSrc, setOriginalSrc] = useState<string | null>(null);
  const [originalName, setOriginalName] = useState("");
  const [cutout, setCutout] = useState<HTMLImageElement | null>(null);
  const [processing, setProcessing] = useState(false);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [shareNote, setShareNote] = useState("");

  // Redraw whenever the punchline or the extracted subject changes.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        await waitForFonts();
        if (cancelled || !canvasRef.current) return;
        if (cutout) {
          drawCutoutSticker({ canvas: canvasRef.current, cutout, text });
        } else {
          drawSticker({ canvas: canvasRef.current, text, emoji });
        }
        setError("");
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not render the sticker.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [text, emoji, cutout]);

  const handleFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!ACCEPTED_TYPES.includes(file.type)) {
      setError("Please pick a JPG, PNG or WEBP image.");
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setError("That image is over 10 MB. Please pick a smaller file.");
      return;
    }

    setError("");
    setProcessing(true);
    const reader = new FileReader();
    reader.onload = async () => {
      const src = typeof reader.result === "string" ? reader.result : null;
      if (!src) {
        setProcessing(false);
        setError("Could not read that file. Try another image.");
        return;
      }
      try {
        const blob = await removeBackground(file);
        const cutoutUrl = URL.createObjectURL(blob);
        const img = await loadImage(cutoutUrl);
        // Success: keep the original for display, the cutout for rendering.
        setOriginalSrc(src);
        setOriginalName(file.name);
        setCutout(img);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Background removal failed.");
      } finally {
        setProcessing(false);
      }
    };
    reader.onerror = () => {
      setProcessing(false);
      setError("Could not read that file. Try another image.");
    };
    reader.readAsDataURL(file);
  };

  const clearImage = () => {
    setOriginalSrc(null);
    setOriginalName("");
    setCutout(null);
    setError("");
  };

  const handleDownload = async () => {
    if (!canvasRef.current) return;
    setSaving(true);
    setError("");
    try {
      await downloadPng(canvasRef.current, `desimeme-sticker-${index}.png`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed. Please try again.");
    } finally {
      setSaving(false);
    }
  };

  const handleShare = async () => {
    if (!canvasRef.current || sharing || processing || saving) return;
    setSharing(true);
    setShareNote("");
    try {
      // Identical PNG blob as Download Sticker: alpha channel untouched, no
      // background flattened in, never converted to JPG.
      const blob = await canvasToPngBlob(canvasRef.current);
      const outcome = await shareGeneratedImage(blob, {
        filename: `desimeme-sticker-${index}.png`,
        title: "DesiMeme AI sticker",
        text,
      });
      if (outcome === "unsupported") {
        setShareNote(
          "Native sharing isn't available in this browser. Use Download sticker, then share the file from your device."
        );
      }
      // "shared" and "cancelled" (user closed the sheet) show no message.
    } catch {
      setShareNote("Couldn't open the share sheet. Use Download sticker instead.");
    } finally {
      setSharing(false);
    }
  };

  return (
    <div className="preview-box">
      <div className="preview-head">
        <h4>Sticker preview</h4>
        <span className="hint">Punchline {index} of 5 · transparent PNG</span>
      </div>

      {/* Upload controls */}
      <div className="sticker-upload-row">
        <label className={`tpl${cutout ? " active" : ""}`}>
          <ImageUp size={14} />
          {processing ? "Removing background…" : cutout ? "Replace image" : "Upload image"}
          <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleFile} disabled={processing} />
        </label>
        {originalSrc && (
          <div className="original-thumb">
            <img src={originalSrc} alt="Uploaded original" />
            <span className="original-label" title={originalName}>Original</span>
            <button type="button" className="thumb-clear" title="Remove image" onClick={clearImage} disabled={processing}>
              <X size={13} />
            </button>
          </div>
        )}
        <span className="hint">JPG, PNG or WEBP · max 10 MB</span>
      </div>

      {processing && (
        <p className="processing-note" role="status">
          <Loader2 size={14} className="spin" /> Extracting the subject &amp; removing background…
        </p>
      )}

      {/* Checkerboard is CSS only - the exported PNG has real alpha transparency. */}
      <div className="sticker-canvas-wrap">
        <canvas
          ref={canvasRef}
          className="sticker-canvas"
          aria-label={`Sticker preview for punchline ${index}`}
        />
      </div>

      <p className="sticker-punchline">
        <span className="eyebrow">PUNCHLINE {index}</span> {text}
      </p>

      {error && (
        <p className="preview-error" role="alert">
          {error}
        </p>
      )}
      <div className="preview-actions">
        <button
          type="button"
          className="secondary-btn share-btn"
          onClick={handleShare}
          disabled={sharing || processing || saving}
        >
          <Share2 size={16} /> {sharing ? "Opening…" : "Share"}
        </button>
        <button
          type="button"
          className="generate-btn"
          onClick={handleDownload}
          disabled={saving || processing}
        >
          <Download size={16} /> {saving ? "Preparing…" : `Download sticker ${index}`}
        </button>
      </div>
      {shareNote && (
        <p className="share-note" role="status">
          {shareNote}
        </p>
      )}
    </div>
  );
}
