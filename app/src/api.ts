import type { Display, Item, JudgeResult, Settings } from "./types";

async function getJSON<T>(url: string): Promise<T> {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}

export const loadItems = () => getJSON<Item[]>("/generated/items.json");
export const loadDisplay = () => getJSON<Record<string, Display>>("/generated/display.json");
export const loadSettings = () => getJSON<Settings>("/generated/settings.json");

export async function judge(itemId: string, wav: Blob): Promise<JudgeResult> {
  const form = new FormData();
  form.append("item_id", itemId);
  form.append("audio", wav, "recording.wav");
  const r = await fetch("/api/judge", { method: "POST", body: form });
  let body: JudgeResult;
  try {
    body = await r.json();
  } catch {
    throw new Error(`Scoring failed (HTTP ${r.status})`);
  }
  if (body.ok === false && body.error) {
    throw new Error(body.error.message || body.error.code);
  }
  return body;
}
