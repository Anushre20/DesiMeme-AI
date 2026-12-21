export type GenerateMode = "meme" | "sticker";

export interface GenerateRequest {
  text: string;
  mode: GenerateMode;
}

export interface StickerInfo {
  text: string;
  emoji: string;
}

export interface GenerateResponse {
  message: string;
  mode: GenerateMode;
  captions: string[];
  image_url?: string | null;
  /** Sticker phrase + expression returned only in sticker mode. */
  sticker?: StickerInfo | null;
}
