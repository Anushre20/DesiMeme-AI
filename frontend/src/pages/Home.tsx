import { useState } from "react";
import Navbar from "../components/Navbar";
import InputSection from "../components/InputSection";
import ResultSection from "../components/ResultSection";
import { generateContent } from "../services/api";
import type { GenerateMode, GenerateResponse } from "../types";

export default function Home() {
  const [text, setText] = useState("");
  const [mode, setMode] = useState<GenerateMode>("meme");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<GenerateResponse | null>(null);
  const [error, setError] = useState("");

  async function handleGenerate() {
    if (!text.trim()) return;
    setLoading(true);
    setError("");
    setResult(null);
    try {
      const data = await generateContent({ text: text.trim(), mode });
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not connect to the backend.");
    } finally {
      setLoading(false);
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

        <InputSection text={text} setText={setText} mode={mode} setMode={setMode} loading={loading} onGenerate={handleGenerate} />
        <ResultSection result={result} loading={loading} error={error} onRetry={handleGenerate} />

        <footer><span>DesiMeme AI</span> <span>Thoda AI, thoda desi, full funny.</span></footer>
      </main>
    </div>
  );
}
