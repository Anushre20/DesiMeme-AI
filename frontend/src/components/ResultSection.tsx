import { useEffect, useState } from "react";
import { Check, Download, RefreshCw, Sparkles } from "lucide-react";
import type { GenerateResponse } from "../types";
import MemePreview from "./MemePreview";
import StickerPreview from "./StickerPreview";

interface Props {
  result: GenerateResponse | null;
  loading: boolean;
  error: string;
  onRetry: () => void;
}

export default function ResultSection({ result, loading, error, onRetry }: Props) {
  const [selected, setSelected] = useState(0);
  const [templateId, setTemplateId] = useState("saffron");
  const [customImageSrc, setCustomImageSrc] = useState<string | null>(null);

  // A fresh generation starts a fresh preview.
  useEffect(() => {
    setSelected(0);
    setCustomImageSrc(null);
  }, [result]);

  if (loading) {
    return <section className="result-card empty"><div className="loader">✨</div><h3>Finding your funny...</h3><p>Our desi humour engine is warming up.</p></section>;
  }

  if (error) {
    return <section className="result-card empty"><h3>Oops, kuch gadbad ho gayi</h3><p>{error}</p><button className="secondary-btn" onClick={onRetry}><RefreshCw size={16} /> Try again</button></section>;
  }

  if (!result) {
    return <section className="result-card empty"><div className="empty-emoji">😂</div><h3>Your next group-chat legend starts here</h3><p>Enter a situation above and we'll turn it into a meme or sticker idea.</p><div className="sample-chips"><span>Exam stress</span><span>Crush drama</span><span>Monday mood</span></div></section>;
  }

  const isSticker = result.mode === "sticker";
  const caption = result.captions[selected] ?? result.captions[0] ?? "";

  return (
    <section className="result-card">
      <div className="result-heading"><div><span className="eyebrow">YOUR DESI DROP</span><h3>Pick your punchline</h3></div><Sparkles size={20} className="orange-icon" /></div>
      <div className="caption-list">
        {result.captions.map((item, index) => (
          <article
            className={`caption-option${index === selected ? " selected" : ""}`}
            key={`${item}-${index}`}
            onClick={() => setSelected(index)}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setSelected(index); } }}
            aria-pressed={index === selected}
          >
            <span className="option-number">0{index + 1}</span><p>{item}</p>
            {index === selected
              ? <span className="picked-badge" title="Shown in preview"><Check size={15} /></span>
              : <button title="Copy caption" onClick={(e) => { e.stopPropagation(); navigator.clipboard.writeText(item); }}><Download size={15} /></button>}
          </article>
        ))}
      </div>

      {isSticker ? (
        // No key: the component stays mounted so the extracted cutout survives
        // punchline switches (only the text prop changes -> canvas redraw).
        <StickerPreview
          text={caption}
          emoji={result.sticker?.emoji || "😂"}
          index={selected + 1}
        />
      ) : (
        <MemePreview
          caption={caption}
          templateId={templateId}
          onTemplateChange={setTemplateId}
          customImageSrc={customImageSrc}
          onCustomImageChange={setCustomImageSrc}
        />
      )}

      <p className="backend-note">{result.message}</p>
    </section>
  );
}
