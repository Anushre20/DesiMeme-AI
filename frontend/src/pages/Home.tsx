import { useState } from "react";
import Navbar from "../components/Navbar";
import InputSection from "../components/InputSection";
import ResultSection from "../components/ResultSection";
import { generateContent } from "../services/api";
import type { GenerateMode, GenerateResponse } from "../types";

/** Everything remembered for one mode's generation history. */
interface ModeHistory {
  prompt: string;
  captions: string[];
}

const EMPTY_HISTORY: Record<GenerateMode, ModeHistory> = {
  meme: { prompt: "", captions: [] },
  sticker: { prompt: "", captions: [] },
};

export default function Home() {
  const [text, setText] = useState("");
  const [mode, setMode] = useState<GenerateMode>("meme");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<GenerateResponse | null>(null);
  const [error, setError] = useState("");
  // "Generate 5 More" state, kept separate so the existing results stay visible.
  const [moreLoading, setMoreLoading] = useState(false);
  const [moreError, setMoreError] = useState("");
  // Separate punchline history per mode; reset only on a fresh generation.
  const [history, setHistory] = useState<Record<GenerateMode, ModeHistory>>(EMPTY_HISTORY);
  // Bumped on every fresh generation so previews reset, but NOT on appends.
  const [generationId, setGenerationId] = useState(0);

  async function handleGenerate() {
    const prompt = text.trim();
    if (!prompt || loading || moreLoading) return;
    setLoading(true);
    setError("");
    setMoreError("");
    setResult(null);
    try {
      const data = await generateContent({ text: prompt, mode });
      setResult(data);
      // A fresh generation starts a fresh history for this mode.
      setHistory((prev) => ({ ...prev, [mode]: { prompt, captions: data.captions } }));
      setGenerationId((id) => id + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not connect to the backend.");
    } finally {
      setLoading(false);
    }
  }

  async function handleGenerateMore() {
    if (!result || loading || moreLoading) return;
    // Act on the displayed results: same prompt, same mode as that batch.
    const targetMode = result.mode;
    const { prompt, captions: previous } = history[targetMode];
    if (!prompt || previous.length === 0) return;
    setMoreLoading(true);
    setMoreError("");
    try {
      const data = await generateContent({
        text: prompt,
        mode: targetMode,
        exclude_captions: previous,
      });
      // Append: never replace the earlier punchlines or the current preview state.
      setHistory((prev) => ({
        ...prev,
        [targetMode]: { prompt, captions: [...previous, ...data.captions] },
      }));
      setResult((prev) =>
        prev
          ? {
              ...prev,
              captions: [...prev.captions, ...data.captions],
              sticker: data.sticker ?? prev.sticker,
              message: `${data.captions.length} more punchlines added — ${previous.length + data.captions.length} total ✨`,
            }
          : prev
      );
    } catch (err) {
      setMoreError(err instanceof Error ? err.message : "Could not generate more punchlines.");
    } finally {
      setMoreLoading(false);
    }
  }

  return (
    <div className="app-shell">
      <Navbar />
      <main className="home">
        <div className="hero">
          <span className="hero-pill">AI humour, full desi flavour ✨</span>
          <h1>Your chat. Your vibe.<br /><span>Our meme magic.</span></h1>
          <p>Turn everyday drama, awkward moments and random thoughts into memes and stickers worth sending.</p>
          <div className="hero-doodles" aria-hidden="true"><span>😂</span><span>अरे यार!</span><span>✨</span></div>
        </div>

        <InputSection text={text} setText={setText} mode={mode} setMode={setMode} loading={loading || moreLoading} onGenerate={handleGenerate} />
        <ResultSection
          result={result}
          loading={loading}
          error={error}
          onRetry={handleGenerate}
          generationId={generationId}
          moreLoading={moreLoading}
          moreError={moreError}
          onGenerateMore={handleGenerateMore}
        />

        <footer><span>DesiMeme AI</span> <span>Thoda AI, thoda desi, full funny.</span></footer>
      </main>
    </div>
  );
}
