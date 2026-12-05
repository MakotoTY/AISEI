<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { judge, loadDisplay, loadItems, loadSettings } from "../api";
import { Recorder } from "../recorder";
import PitchCurve from "../components/PitchCurve.vue";
import type { Display, Item, JudgeResult, Settings } from "../types";

const items = ref<Item[]>([]);
const display = ref<Record<string, Display>>({});
const settings = ref<Settings | null>(null);
const loadError = ref("");
const selectedId = ref<string | null>(null);

type Phase = "idle" | "recording" | "scoring";
const phase = ref<Phase>("idle");
const result = ref<JudgeResult | null>(null);
const error = ref("");
const recorder = new Recorder();
let maxTimer: number | undefined;

onMounted(async () => {
  try {
    [items.value, display.value, settings.value] = await Promise.all([loadItems(), loadDisplay(), loadSettings()]);
    const first = groups.value[0]?.items[0];
    if (first) selectedId.value = first.id;
  } catch (e) {
    loadError.value = String(e instanceof Error ? e.message : e);
  }
});
onBeforeUnmount(() => recorder.cancel());

const groups = computed(() => {
  const order = settings.value?.groups ?? [...new Set(items.value.map((i) => i.reading))];
  return order
    .map((reading) => ({ reading, items: items.value.filter((i) => i.reading === reading) }))
    .filter((g) => g.items.length);
});
const item = computed(() => items.value.find((i) => i.id === selectedId.value) ?? null);
const disp = computed(() => (item.value ? display.value[item.value.id] : undefined));
const tip = computed(() => (item.value ? settings.value?.tips?.[item.value.reading] : undefined));
const audioSrc = computed(() =>
  item.value ? "/" + (disp.value?.audio ?? `generated/audio/${item.value.id}.wav`) : "",
);
// word morae + the particle ガ, aligned with the HL string
const hlCells = computed(() => {
  if (!item.value || !disp.value) return [];
  const kana = [...item.value.moras, "ガ"];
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

async function stopAndScore() {
  window.clearTimeout(maxTimer);
  const id = selectedId.value;
  if (!id) return;
  phase.value = "scoring";
  try {
    const wav = await recorder.stop();
    const r = await judge(id, wav);
    if (selectedId.value === id) result.value = r;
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
    <p v-if="loadError" class="banner error">
      Could not load the generated content ({{ loadError }}). Run the factory first so
      <code>app/public/generated/</code> exists, and start the server.
    </p>

    <div v-if="settings?.target" class="target">
      Built for this learner's weakest pattern:
      <strong class="jp">{{ settings.target.label }}</strong>
      <span class="muted">(diagnosis score {{ Math.round(settings.target.score * 100) }}%)</span>
    </div>

    <div class="layout">
      <nav class="groups" aria-label="Minimal-pair groups">
        <article v-for="g in groups" :key="g.reading" class="card">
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
            <div class="surface-big jp">{{ item.surface }}<span class="ga">が</span></div>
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
          Say <strong class="jp">「{{ item.surface }}が」</strong> after pressing Record.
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
@media (max-width: 760px) { .layout { grid-template-columns: 1fr; } }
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
</style>
