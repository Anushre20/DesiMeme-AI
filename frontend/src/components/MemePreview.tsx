import { useEffect, useRef, useState } from "react";
import type { ChangeEvent } from "react";
import { Download, Share2, Upload, X } from "lucide-react";
import {
  MEME_TEMPLATES,
  canvasToPngBlob,
  drawMeme,
  downloadPng,
  waitForFonts,
} from "../lib/canvasRenderer";
import { shareGeneratedImage } from "../lib/shareImage";

interface Props {
  caption: string;
  templateId: string;
  onTemplateChange: (id: string) => void;
  customImageSrc: string | null;
  onCustomImageChange: (src: string | null) => void;
}

export default function MemePreview({
  caption,
  templateId,
  onTemplateChange,
  customImageSrc,
  onCustomImageChange,
}: Props) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [shareNote, setShareNote] = useState("");

  // Load a user-uploaded background (data URL -> HTMLImageElement).
  useEffect(() => {
    if (!customImageSrc) {
      setImage(null);
      return;
    }
    let cancelled = false;
    const img = new Image();
    img.onload = () => {
      if (!cancelled) {
        setImage(img);
        setError("");
      }
    };
    img.onerror = () => {
      if (!cancelled) setError("That image could not be loaded. Try a different file.");
    };
    img.src = customImageSrc;
    return () => {
      cancelled = true;
    };
  }, [customImageSrc]);

  // Redraw the preview whenever the caption, template or image changes.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        await waitForFonts();
        if (cancelled || !canvasRef.current) return;
        drawMeme({ canvas: canvasRef.current, caption, templateId, image });
        setError("");
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : "Could not render the meme.");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [caption, templateId, image]);

  const handleFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      setError("Please pick an image file (JPG, PNG or WebP).");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setError("");
      onCustomImageChange(typeof reader.result === "string" ? reader.result : null);
    };
    reader.onerror = () => setError("Could not read that file. Try another image.");
    reader.readAsDataURL(file);
  };

  const handleDownload = async () => {
    if (!canvasRef.current) return;
    setSaving(true);
    setError("");
    try {
      await downloadPng(canvasRef.current, `desimeme-meme-${Date.now()}.png`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed. Please try again.");
    } finally {
      setSaving(false);
    }
  };

  const handleShare = async () => {
    if (!canvasRef.current || sharing || saving) return;
    setSharing(true);
    setShareNote("");
    try {
      // Same canvas blob the download uses -> shared file matches the preview.
      const blob = await canvasToPngBlob(canvasRef.current);
      const outcome = await shareGeneratedImage(blob, {
        filename: `desimeme-meme-${Date.now()}.png`,
        title: "DesiMeme AI meme",
        text: caption,
      });
      if (outcome === "unsupported") {
        setShareNote(
          "Native sharing isn't available in this browser. Use Download Meme, then share the file from your device."
        );
      }
      // "shared" and "cancelled" (user closed the sheet) show no message.
    } catch {
      setShareNote("Couldn't open the share sheet. Use Download Meme instead.");
    } finally {
      setSharing(false);
    }
  };

  return (
    <div className="preview-box">
      <div className="preview-head">
        <h4>Meme preview</h4>
        <span className="hint">Tap any caption to switch the text</span>
      </div>
      <div className="meme-canvas-wrap">
        <canvas
          ref={canvasRef}
          className="meme-canvas"
          aria-label="Meme preview with your selected caption"
        />
      </div>
      <div className="template-row" role="group" aria-label="Meme background templates">
        {MEME_TEMPLATES.map((tpl) => (
          <button
            key={tpl.id}
            type="button"
            className={`tpl${templateId === tpl.id && !customImageSrc ? " active" : ""}`}
            onClick={() => onTemplateChange(tpl.id)}
          >
            <span className="tpl-swatch" style={{ background: tpl.swatch }} />
            {tpl.name}
          </button>
        ))}
        <label className={`tpl${customImageSrc ? " active" : ""}`}>
          <Upload size={13} />
          {customImageSrc ? "Custom image" : "Upload"}
          <input type="file" accept="image/*" onChange={handleFile} />
        </label>
        {customImageSrc && (
          <button type="button" className="tpl" onClick={() => onCustomImageChange(null)}>
            <X size={13} /> Clear
          </button>
        )}
      </div>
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
          disabled={sharing || saving}
        >
          <Share2 size={16} /> {sharing ? "Opening…" : "Share"}
        </button>
        <button type="button" className="generate-btn" onClick={handleDownload} disabled={saving}>
          <Download size={16} /> {saving ? "Preparing…" : "Download Meme"}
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
