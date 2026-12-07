// Content and runtime shapes of the pitch-minimal-pair module (content.schema.json, SPEC §4).

export interface Item {
  id: string;
  surface: string;
  reading: string;
  accent: number;
  moras: string[];
  type: string;
}

export interface Display {
  bracket: string;
  hl: string;
  audio: string; // relative to the content folder
}

export interface PitchContent {
  module: "ja-pitch-accent/pitch-minimal-pair";
  items: Item[];
  display: Record<string, Display>;
  groups: string[];
  tips: Record<string, string>;
  carrier: string;
  target?: { label: string; score: number };
  credits: string[];
}

export interface Mora {
  kana: string;
  start: number;
  end: number;
  f0_hz: number | null;
  st: number | null;
}

export interface JudgeResult {
  ok?: boolean;
  pass: boolean;
  expected_accent?: number;
  estimated_accent: number | null;
  expected_hl?: string;
  estimated_hl?: string;
  moras?: Mora[];
  message_ja?: string;
  reason?: string;
  error?: { code: string; message?: string };
}
