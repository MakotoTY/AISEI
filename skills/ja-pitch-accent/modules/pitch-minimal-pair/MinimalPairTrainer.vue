<script setup lang="ts">
// Module ja-pitch-accent/pitch-minimal-pair: listen to a model, record, get the accent judged.
// Self-contained: loads its content from contentUrl and posts recordings only to judgeUrl (this app's server).
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { Recorder } from "./recorder";
import PitchCurve from "./PitchCurve.vue";
import type { JudgeResult, PitchContent } from "./types";

const props = withDefaults(
  defineProps<{
    contentUrl?: string;
    judgeUrl?: string;
    /** readings (katakana) to show; default: every group in the content */
    groups?: string[];
    /** show the "built for your weakest pattern" line */
    showTarget?: boolean;
  }>(),
  {
    contentUrl: "content/pitch-minimal-pair/content.json",
    judgeUrl: "/api/m/ja-pitch-accent/pitch-minimal-pair/judge",
    groups: undefined,
    showTarget: true,
  },
);
const emit = defineEmits<{ scored: [result: JudgeResult, itemId: string] }>();

const content = ref<PitchContent | null>(null);
const loadError = ref("");
const selectedId = ref<string | null>(null);
type Phase = "idle" | "recording" | "scoring";
const phase = ref<Phase>("idle");
const result = ref<JudgeResult | null>(null);
const error = ref("");
const recorder = new Recorder();
let maxTimer: number | undefined;

const base = computed(() => props.contentUrl.replace(/[^/]*$/, ""));

onMounted(async () => {
  try {
    const r = await fetch(props.contentUrl, { cache: "no-store" });
    if (!r.ok) throw new Error(`${props.contentUrl}: HTTP ${r.status}`);
    content.value = await r.json();
    const first = groupList.value[0]?.items[0];
    if (first) selectedId.value = first.id;
  } catch (e) {
    loadError.value = String(e instanceof Error ? e.message : e);
  }
});
onBeforeUnmount(() => recorder.cancel());

const groupList = computed(() => {
  const c = content.value;
  if (!c) return [];
  const order = (props.groups?.length ? props.groups : c.groups).filter((g) => c.groups.includes(g));
  return order
    .map((reading) => ({ reading, items: c.items.filter((i) => i.reading === reading) }))
    .filter((g) => g.items.length);
});
const item = computed(() => content.value?.items.find((i) => i.id === selectedId.value) ?? null);
const disp = computed(() => (item.value ? content.value?.display[item.value.id] : undefined));
const tip = computed(() => (item.value ? content.value?.tips?.[item.value.reading] : undefined));
const carrier = computed(() => content.value?.carrier ?? "ガ");
const audioSrc = computed(() => (disp.value ? base.value + disp.value.audio : ""));
const hlCells = computed(() => {
  if (!item.value || !disp.value) return [];
  const kana = [...item.value.moras, ...carrier.value];
  return [...disp.value.hl].map((c, i) => ({ kana: kana[i] ?? "", high: c === "H" }));
});

watch(selectedId, () => {
  if (phase.value === "recording") recorder.cancel();
  phase.value = "idle";
  result.value = null;
  error.value = "";
});

const player = ref<HTMLAudioElement | null>(null);
function playModel() {
  if (!player.value) return;
  player.value.currentTime = 0;
  player.value.play().catch(() => (error.value = "Could not play the model audio."));
}

async function toggleRecord() {
  error.value = "";
  if (phase.value === "recording") return stopAndScore();
  if (phase.value !== "idle") return;
  try {
    await recorder.start();
    result.value = null;
    phase.value = "recording";
    maxTimer = window.setTimeout(() => phase.value === "recording" && stopAndScore(), 5000);
  } catch {
    error.value = "Microphone access was blocked. Allow the microphone and try again.";
  }
}

async function judge(itemId: string, wav: Blob): Promise<JudgeResult> {
  const form = new FormData();
  form.append("item_id", itemId);
  form.append("audio", wav, "recording.wav");
  const r = await fetch(props.judgeUrl, { method: "POST", body: form });
  let body: JudgeResult;
  try {
    body = await r.json();
  } catch {
    throw new Error(`Scoring failed (HTTP ${r.status})`);
  }
  if (body.ok === false && body.error) throw new Error(body.error.message || body.error.code);
  return body;
}

async function stopAndScore() {
  window.clearTimeout(maxTimer);
  const id = selectedId.value;
  if (!id) return;
  phase.value = "scoring";
  try {
    const wav = await recorder.stop();
    const r = await judge(id, wav);
    if (selectedId.value === id) result.value = r;
    emit("scored", r, id);
  } catch (e) {
    error.value = String(e instanceof Error ? e.message : e);
  } finally {
    phase.value = "idle";
  }
}

const verdict = computed(() => {
  const r = result.value;
  if (!r) return null;
  if (r.estimated_accent == null) return { cls: "unsure", label: "Couldn't judge" };
  return r.pass ? { cls: "pass", label: "Pass" } : { cls: "fail", label: "Try again" };
});
</script>

<template>
  <section class="practice">
    <p v-if="loadError" class="banner error">Could not load the practice content ({{ loadError }}).</p>

    <div v-if="showTarget && content?.target" class="target">
      Built for this learner's weakest pattern:
      <strong class="jp">{{ content.target.label }}</strong>
      <span class="muted">(diagnosis score {{ Math.round(content.target.score * 100) }}%)</span>
    </div>

    <p class="howto">
      <b>1</b> Pick a word <b>2</b> ▶ Play the model <b>3</b> ● Record yourself saying it with
      <span class="jp">が</span> <b>4</b> See where your pitch fell
    </p>

    <div class="layout">
      <nav class="groups" aria-label="Minimal-pair groups">
        <article v-for="g in groupList" :key="g.reading" class="card">
          <h3 class="jp">{{ g.reading }}</h3>
          <div class="words">
            <button
              v-for="it in g.items"
              :key="it.id"
              class="word jp"
              :class="{ active: it.id === selectedId }"
              @click="selectedId = it.id"
            >
              <span class="surface">{{ it.surface }}</span>
              <span class="type">{{ it.type }}</span>
            </button>
          </div>
        </article>
      </nav>

      <div v-if="item" class="detail">
        <div class="head">
          <div>
            <div class="surface-big jp">{{ item.surface }}<span class="ga">{{ carrier === "ガ" ? "が" : carrier }}</span></div>
            <div class="bracket jp">{{ disp?.bracket }}</div>
          </div>
          <div class="hl" :aria-label="`Pitch pattern ${disp?.hl}`">
            <div v-for="(c, i) in hlCells" :key="i" class="cell" :class="{ high: c.high }">
              <span class="jp">{{ c.kana }}</span>
              <small>{{ c.high ? "H" : "L" }}</small>
            </div>
          </div>
        </div>

        <p v-if="tip" class="tip jp">{{ tip }}</p>

        <div class="controls">
          <button class="btn secondary" @click="playModel">▶ Play model</button>
          <audio ref="player" :src="audioSrc" preload="auto"></audio>
          <button
            class="btn record"
            :class="{ live: phase === 'recording' }"
            :disabled="phase === 'scoring'"
            @click="toggleRecord"
          >
            {{ phase === "recording" ? "■ Stop & score" : phase === "scoring" ? "Scoring…" : "● Record" }}
          </button>
        </div>
        <p class="prompt">
          Say <strong class="jp">「{{ item.surface }}{{ carrier === "ガ" ? "が" : carrier }}」</strong> after pressing Record.
          <span class="muted">Recording stops automatically after 5 s.</span>
        </p>

        <p v-if="error" class="banner error">{{ error }}</p>

        <div v-if="result && verdict" class="result" :class="verdict.cls">
          <div class="verdict">{{ verdict.label }}</div>
          <p class="msg jp">{{ result.message_ja }}</p>
          <dl class="hls">
            <div><dt>Expected</dt><dd class="mono">{{ result.expected_hl ?? disp?.hl }}</dd></div>
            <div><dt>Heard</dt><dd class="mono">{{ result.estimated_hl ?? "—" }}</dd></div>
          </dl>
          <PitchCurve
            v-if="result.moras?.length"
            :moras="result.moras"
            :expected-hl="result.expected_hl ?? disp?.hl ?? ''"
          />
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.target { margin-bottom: 18px; color: var(--ink); }
.muted { color: var(--muted); }
.layout { display: grid; grid-template-columns: minmax(220px, 300px) 1fr; gap: 24px; align-items: start; }
.howto { margin: 0 0 14px; color: var(--muted); font-size: 14px; }
.howto b { display: inline-grid; place-items: center; width: 20px; height: 20px; margin: 0 4px 0 8px; border-radius: 50%;
  background: var(--accent-soft); color: var(--accent-ink); font-size: 12px; }
.howto b:first-child { margin-left: 0; }
.groups { display: grid; gap: 12px; }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px; }
.card h3 { margin: 0 0 8px; font-size: 15px; color: var(--muted); font-weight: 600; }
.words { display: flex; flex-wrap: wrap; gap: 8px; }
.word { display: flex; flex-direction: column; align-items: center; gap: 2px; min-width: 64px; padding: 8px 12px;
  border: 1px solid var(--line); border-radius: 10px; background: var(--bg); color: var(--ink); cursor: pointer; }
.word:hover { border-color: var(--accent); }
.word.active { border-color: var(--accent); background: var(--accent-soft); }
.word .surface { font-size: 22px; font-weight: 700; }
.word .type { font-size: 11px; color: var(--muted); }
.detail { background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 20px 22px; display: grid; gap: 14px; }
.head { display: flex; justify-content: space-between; gap: 20px; flex-wrap: wrap; align-items: flex-end; }
.surface-big { font-size: 44px; font-weight: 700; line-height: 1.1; }
.surface-big .ga { font-size: 28px; color: var(--muted); margin-left: 2px; }
.bracket { font-size: 22px; letter-spacing: 0.06em; margin-top: 6px; }
.hl { display: flex; gap: 4px; align-items: flex-end; }
.cell { width: 44px; height: 70px; display: flex; flex-direction: column; justify-content: flex-end; align-items: center;
  padding-bottom: 6px; border-radius: 8px; background: var(--bg); border: 1px solid var(--line); }
.cell.high { justify-content: flex-start; padding-top: 6px; background: var(--accent-soft); border-color: var(--accent); }
.cell span { font-size: 18px; }
.cell small { font-size: 10px; color: var(--muted); }
.tip { margin: 0; padding: 10px 14px; border-left: 3px solid var(--accent); background: var(--bg); border-radius: 6px; }
.controls { display: flex; gap: 10px; flex-wrap: wrap; }
.prompt { margin: 0; font-size: 14px; }
.result { border-radius: 12px; padding: 14px 16px; border: 1px solid var(--line); background: var(--bg); display: grid; gap: 8px; }
.result.pass { border-color: var(--pass); }
.result.fail { border-color: var(--fail); }
.result.unsure { border-color: var(--muted); }
.verdict { font-size: 22px; font-weight: 700; }
.pass .verdict { color: var(--pass); }
.fail .verdict { color: var(--fail); }
.msg { margin: 0; font-size: 16px; }
.hls { display: flex; gap: 24px; margin: 0; }
.hls div { display: flex; gap: 8px; align-items: baseline; }
.hls dt { color: var(--muted); font-size: 13px; }
.hls dd { margin: 0; font-size: 18px; letter-spacing: 0.1em; }
@media (max-width: 760px) {
  /* one column: practice panel first, compact word list under it */
  .layout { grid-template-columns: 1fr; gap: 14px; }
  .detail { order: -1; padding: 16px; }
  .groups { display: flex; flex-wrap: wrap; gap: 8px; }
  .card { padding: 8px 10px; display: flex; align-items: center; gap: 8px; }
  .card h3 { margin: 0; font-size: 12px; }
  .words { gap: 6px; }
  .word { min-width: 0; padding: 4px 9px; flex-direction: row; gap: 5px; align-items: baseline; }
  .word .surface { font-size: 17px; }
}
</style>
