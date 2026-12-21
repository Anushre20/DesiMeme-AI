import { ImagePlus, MessageCircle, Sparkles } from "lucide-react";
import type { GenerateMode } from "../types";

interface Props {
  text: string;
  setText: (value: string) => void;
  mode: GenerateMode;
  setMode: (value: GenerateMode) => void;
  loading: boolean;
  onGenerate: () => void;
}

export default function InputSection({
  text, setText, mode, setMode, loading, onGenerate
}: Props) {
  return (
    <section className="input-card">
      <div className="mode-tabs">
        <button className={mode === "meme" ? "tab active" : "tab"} onClick={() => setMode("meme")}>
          <MessageCircle size={16} /> Make a meme
        </button>
        <button className={mode === "sticker" ? "tab active" : "tab"} onClick={() => setMode("sticker")}>
          <ImagePlus size={16} /> Make a sticker
        </button>
      </div>

      <label htmlFor="idea">What's the situation? Tell us in your own words.</label>
      <textarea
        id="idea"
        value={text}
        onChange={(event) => setText(event.target.value)}
        placeholder={'"Kal exam hai aur abhi tak kuch nahi padha 😭"\nPaste a chat, describe a moment, or drop a funny thought...'}
        maxLength={1000}
      />
      <div className="input-footer">
        <span>{text.length}/1000</span>
        <button className="generate-btn" onClick={onGenerate} disabled={loading || !text.trim()}>
          <Sparkles size={17} /> {loading ? "Cooking up..." : "Generate"}
        </button>
      </div>
      <p className="privacy-note">Keep private chats and photos personal. Don't upload anything without permission.</p>
    </section>
  );
}
