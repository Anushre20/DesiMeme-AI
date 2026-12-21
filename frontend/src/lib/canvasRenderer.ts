// Local canvas rendering for meme + sticker previews.
// Everything is drawn client-side and exported as a real PNG file, so the
// download contains the artwork itself (background + caption, or a sticker
// with genuine alpha transparency) - never a screenshot of the page.

export const MEME_SIZE = 1080;
export const STICKER_SIZE = 1024;

export interface MemeTemplate {
  id: string;
  name: string;
  /** CSS gradient shown in the template picker */
  swatch: string;
  draw: (ctx: CanvasRenderingContext2D, size: number) => void;
}

const TAU = Math.PI * 2;

/* ------------------------------- templates ------------------------------- */

const CHAI_DOODLES: ReadonlyArray<readonly [number, number, number]> = [
  [0.14, 0.18, 46], [0.82, 0.12, 34], [0.9, 0.42, 52], [0.1, 0.55, 30],
  [0.78, 0.78, 44], [0.2, 0.86, 38], [0.5, 0.07, 26], [0.44, 0.93, 30],
];

export const MEME_TEMPLATES: MemeTemplate[] = [
  {
    id: "saffron",
    name: "Saffron Sunset",
    swatch: "linear-gradient(135deg,#ffc46b,#e8590c)",
    draw: (ctx, s) => {
      const g = ctx.createLinearGradient(0, 0, 0, s);
      g.addColorStop(0, "#ffc46b");
      g.addColorStop(0.55, "#ff8a3d");
      g.addColorStop(1, "#e8590c");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      const glow = ctx.createRadialGradient(s * 0.5, s * 0.3, 0, s * 0.5, s * 0.3, s * 0.65);
      glow.addColorStop(0, "rgba(255,255,255,0.35)");
      glow.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = glow;
      ctx.fillRect(0, 0, s, s);
    },
  },
  {
    id: "chai",
    name: "Chai Cream",
    swatch: "linear-gradient(135deg,#fff3e2,#f0c9a4)",
    draw: (ctx, s) => {
      ctx.fillStyle = "#fff3e2";
      ctx.fillRect(0, 0, s, s);
      ctx.lineWidth = 7;
      ctx.strokeStyle = "rgba(237,123,53,0.30)";
      for (const [fx, fy, r] of CHAI_DOODLES) {
        ctx.beginPath();
        ctx.arc(fx * s, fy * s, r, 0, TAU);
        ctx.stroke();
      }
      ctx.fillStyle = "rgba(237,123,53,0.16)";
      for (const [fx, fy] of CHAI_DOODLES) {
        ctx.beginPath();
        ctx.arc(fx * s + 60, fy * s + 40, 7, 0, TAU);
        ctx.fill();
      }
    },
  },
  {
    id: "masala",
    name: "Midnight Masala",
    swatch: "linear-gradient(135deg,#3b2f2a,#141110)",
    draw: (ctx, s) => {
      const g = ctx.createLinearGradient(0, 0, s, s);
      g.addColorStop(0, "#3b2f2a");
      g.addColorStop(1, "#141110");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      ctx.fillStyle = "rgba(255,255,255,0.08)";
      for (let y = 34; y < s; y += 92) {
        const offset = (Math.round(y / 92) % 2) * 46;
        for (let x = 34 + offset; x < s; x += 92) {
          ctx.beginPath();
          ctx.arc(x, y, 4, 0, TAU);
          ctx.fill();
        }
      }
    },
  },
  {
    id: "rose",
    name: "Rose Falooda",
    swatch: "linear-gradient(135deg,#ff9a9e,#fe5d8f)",
    draw: (ctx, s) => {
      const g = ctx.createLinearGradient(0, 0, 0, s);
      g.addColorStop(0, "#ff9a9e");
      g.addColorStop(1, "#fe5d8f");
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, s, s);
      const soft = ctx.createRadialGradient(s * 0.78, s * 0.24, 0, s * 0.78, s * 0.24, s * 0.5);
      soft.addColorStop(0, "rgba(255,255,255,0.35)");
      soft.addColorStop(1, "rgba(255,255,255,0)");
      ctx.fillStyle = soft;
      ctx.fillRect(0, 0, s, s);
    },
  },
];

/* -------------------------------- text utils ----------------------------- */

const memeFont = (px: number) => `900 ${px}px Nunito, "Arial Black", Impact, sans-serif`;

/** Classic meme split: first half on top, second half at the bottom. */
function splitCaption(caption: string): { top: string; bottom: string } {
  const words = caption.trim().split(/\s+/).filter(Boolean);
  if (words.length <= 4) return { top: "", bottom: words.join(" ") };
  const mid = Math.ceil(words.length / 2);
  return { top: words.slice(0, mid).join(" "), bottom: words.slice(mid).join(" ") };
}

function wrapWords(ctx: CanvasRenderingContext2D, text: string, maxWidth: number): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const candidate = line ? `${line} ${word}` : word;
    if (ctx.measureText(candidate).width <= maxWidth) {
      line = candidate;
      continue;
    }
    if (line) {
      lines.push(line);
      line = "";
    }
    // The word alone may still be too wide: hard-split it by characters.
    let chunk = "";
    for (const ch of word) {
      if (chunk && ctx.measureText(chunk + ch).width > maxWidth) {
        lines.push(chunk);
        chunk = ch;
      } else {
        chunk += ch;
      }
    }
    line = chunk;
  }
  if (line) lines.push(line);
  return lines;
}

/** White text with a dark outline + soft shadow - readable on any background. */
function paintLines(
  ctx: CanvasRenderingContext2D,
  lines: string[],
  centerX: number,
  firstLineCenterY: number,
  fontSize: number,
  lineHeight: number
): void {
  ctx.font = memeFont(fontSize);
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.lineJoin = "round";
  ctx.lineWidth = Math.max(4, fontSize * 0.16);
  ctx.strokeStyle = "#20130a";
  ctx.shadowColor = "rgba(0,0,0,0.55)";
  ctx.shadowBlur = fontSize * 0.3;
  ctx.shadowOffsetY = fontSize * 0.12;
  lines.forEach((line, i) => {
    const y = firstLineCenterY + i * lineHeight;
    ctx.strokeText(line, centerX, y);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(line, centerX, y);
  });
  ctx.shadowColor = "transparent";
  ctx.shadowBlur = 0;
  ctx.shadowOffsetY = 0;
}

/* --------------------------------- meme ---------------------------------- */

export interface MemeDrawOptions {
  canvas: HTMLCanvasElement;
  caption: string;
  templateId: string;
  image?: HTMLImageElement | null;
}

function drawCover(ctx: CanvasRenderingContext2D, img: HTMLImageElement, size: number): void {
  const scale = Math.max(size / img.naturalWidth, size / img.naturalHeight);
  const w = img.naturalWidth * scale;
  const h = img.naturalHeight * scale;
  ctx.drawImage(img, (size - w) / 2, (size - h) / 2, w, h);
}

function drawScrim(ctx: CanvasRenderingContext2D, size: number, zone: "top" | "bottom"): void {
  const g =
    zone === "top"
      ? ctx.createLinearGradient(0, 0, 0, size * 0.42)
      : ctx.createLinearGradient(0, size, 0, size * 0.58);
  g.addColorStop(0, "rgba(0,0,0,0.52)");
  g.addColorStop(1, "rgba(0,0,0,0)");
  ctx.fillStyle = g;
  ctx.fillRect(0, zone === "top" ? 0 : size * 0.58, size, zone === "top" ? size * 0.42 : size * 0.42);
}

function drawMemeText(ctx: CanvasRenderingContext2D, size: number, caption: string): void {
  const { top, bottom } = splitCaption(caption.toUpperCase());
  const margin = Math.round(size * 0.07);
  const maxWidth = size - margin * 2;
  const hasTop = top.length > 0;

  const topZone = size * 0.4 - margin;
  const bottomZone = hasTop ? size * 0.4 - margin : size * 0.5;

  let fontSize = Math.round(size * 0.078);
  const minFont = Math.round(size * 0.036);
  let topLines: string[] = [];
  let bottomLines: string[] = [];

  for (;;) {
    ctx.font = memeFont(fontSize);
    const lineHeight = Math.round(fontSize * 1.12);
    topLines = hasTop ? wrapWords(ctx, top, maxWidth) : [];
    bottomLines = wrapWords(ctx, bottom, maxWidth);
    const fitsTop = !hasTop || topLines.length * lineHeight <= topZone;
    const fitsBottom = bottomLines.length * lineHeight <= bottomZone;
    if ((fitsTop && fitsBottom) || fontSize <= minFont) break;
    fontSize -= 2;
  }

  const lineHeight = Math.round(fontSize * 1.12);
  if (hasTop && topLines.length) {
    paintLines(ctx, topLines, size / 2, margin + lineHeight / 2, fontSize, lineHeight);
  }
  if (bottomLines.length) {
    const blockHeight = bottomLines.length * lineHeight;
    const firstY = size - margin - blockHeight + lineHeight / 2;
    paintLines(ctx, bottomLines, size / 2, firstY, fontSize, lineHeight);
  }
}

export function drawMeme({ canvas, caption, templateId, image }: MemeDrawOptions): void {
  const size = MEME_SIZE;
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas drawing is not supported in this browser.");

  const template = MEME_TEMPLATES.find((t) => t.id === templateId) ?? MEME_TEMPLATES[0];
  if (image && image.naturalWidth > 0) drawCover(ctx, image, size);
  else template.draw(ctx, size);

  // Dark scrims keep the caption readable on busy or bright backgrounds.
  drawScrim(ctx, size, "top");
  drawScrim(ctx, size, "bottom");
  drawMemeText(ctx, size, caption);
}

/* -------------------------------- sticker -------------------------------- */

const STICKER_GRADIENTS: ReadonlyArray<readonly [string, string]> = [
  ["#ffb347", "#ff5e62"],
  ["#f9d423", "#ff4e50"],
  ["#c471f5", "#fa71cd"],
  ["#43cea2", "#185a9d"],
  ["#f7971e", "#ffd200"],
];

function hashText(text: string): number {
  let h = 0;
  for (let i = 0; i < text.length; i++) h = (h * 31 + text.charCodeAt(i)) >>> 0;
  return h;
}

function drawSparkle(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  r: number,
  alpha: number
): void {
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.moveTo(x, y - r);
  ctx.quadraticCurveTo(x + r * 0.18, y - r * 0.18, x + r, y);
  ctx.quadraticCurveTo(x + r * 0.18, y + r * 0.18, x, y + r);
  ctx.quadraticCurveTo(x - r * 0.18, y + r * 0.18, x - r, y);
  ctx.quadraticCurveTo(x - r * 0.18, y - r * 0.18, x, y - r);
  ctx.fill();
  ctx.restore();
}

export interface StickerDrawOptions {
  canvas: HTMLCanvasElement;
  text: string;
  emoji: string;
}

export function drawSticker({ canvas, text, emoji }: StickerDrawOptions): void {
  const size = STICKER_SIZE;
  const c = size / 2;
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Canvas drawing is not supported in this browser.");
  ctx.clearRect(0, 0, size, size); // everything outside the artwork stays transparent

  const [from, to] = STICKER_GRADIENTS[hashText(text) % STICKER_GRADIENTS.length];
  const artR = Math.round(size * 0.42);
  const border = Math.round(size * 0.028);

  // Die-cut white border with a soft drop shadow.
  ctx.save();
  ctx.shadowColor = "rgba(60,40,20,0.30)";
  ctx.shadowBlur = 30;
  ctx.shadowOffsetY = 14;
  ctx.beginPath();
  ctx.arc(c, c, artR + border, 0, TAU);
  ctx.fillStyle = "#ffffff";
  ctx.fill();
  ctx.restore();

  // Artwork circle with a vibrant gradient.
  ctx.beginPath();
  ctx.arc(c, c, artR, 0, TAU);
  const grad = ctx.createLinearGradient(c - artR, c - artR, c + artR, c + artR);
  grad.addColorStop(0, from);
  grad.addColorStop(1, to);
  ctx.fillStyle = grad;
  ctx.fill();

  // Glossy highlight (the circle path is still active).
  const gloss = ctx.createRadialGradient(c - artR * 0.45, c - artR * 0.55, 0, c, c, artR * 1.25);
  gloss.addColorStop(0, "rgba(255,255,255,0.35)");
  gloss.addColorStop(0.5, "rgba(255,255,255,0.05)");
  gloss.addColorStop(1, "rgba(255,255,255,0)");
  ctx.fillStyle = gloss;
  ctx.fill();

  // Dashed inner ring for that packaged-sticker feel.
  ctx.beginPath();
  ctx.arc(c, c, artR - 26, 0, TAU);
  ctx.strokeStyle = "rgba(255,255,255,0.75)";
  ctx.lineWidth = 5;
  ctx.setLineDash([14, 16]);
  ctx.stroke();
  ctx.setLineDash([]);

  // Expression emoji.
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.font = `170px "Apple Color Emoji", "Segoe UI Emoji", "Noto Color Emoji", sans-serif`;
  ctx.fillText(emoji || "😂", c, c - 130);

  // Sticker phrase: bold, outlined, auto-fitted to at most 3 lines.
  const phrase = text.toUpperCase().trim();
  const maxTextW = artR * 1.5;
  const maxTextH = artR * 1.05;
  let fontSize = 84;
  let lines: string[] = [];
  for (;;) {
    ctx.font = memeFont(fontSize);
    lines = wrapWords(ctx, phrase, maxTextW);
    const blockH = lines.length * fontSize * 1.1;
    if ((lines.length <= 3 && blockH <= maxTextH) || fontSize <= 40) break;
    fontSize -= 2;
  }
  const lineHeight = Math.round(fontSize * 1.1);
  const blockCenter = c + 95;
  const firstY = blockCenter - (lines.length * lineHeight) / 2 + lineHeight / 2;
  paintLines(ctx, lines, c, firstY, fontSize, lineHeight);

  // Little sparkles around the artwork.
  drawSparkle(ctx, c - artR * 0.6, c - artR * 0.52, 26, 0.95);
  drawSparkle(ctx, c + artR * 0.62, c - artR * 0.3, 18, 0.85);
  drawSparkle(ctx, c + artR * 0.52, c + artR * 0.55, 22, 0.9);
}

/* -------------------------------- export --------------------------------- */

/** Wait for web fonts (Nunito) so canvas text uses the right typeface. */
export async function waitForFonts(): Promise<void> {
  try {
    if (document.fonts && document.fonts.ready) await document.fonts.ready;
  } catch {
    // Fonts API unavailable - draw with fallback fonts instead.
  }
}

/** Export the canvas as a real PNG file and trigger a download. */
export function downloadPng(canvas: HTMLCanvasElement, filename: string): Promise<void> {
  return new Promise((resolve, reject) => {
    if (typeof canvas.toBlob !== "function") {
      reject(new Error("PNG export is not supported in this browser."));
      return;
    }
    canvas.toBlob((blob) => {
      if (!blob) {
        reject(new Error("Could not export the PNG image."));
        return;
      }
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
      resolve();
    }, "image/png");
  });
}
