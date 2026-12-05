<script setup lang="ts">
import { computed } from "vue";
import type { Mora } from "../types";

const props = defineProps<{ moras: Mora[]; expectedHl: string }>();

const W = 360, H = 180, PAD_X = 36, PAD_Y = 22;

// symmetric semitone range around the utterance median (0 st)
const range = computed(() => {
  const vals = props.moras.map((m) => Math.abs(m.st ?? 0));
  return Math.max(4, Math.ceil(Math.max(0, ...vals) + 1));
});
const n = computed(() => Math.max(props.moras.length, props.expectedHl.length, 1));
const x = (i: number) => PAD_X + ((i + 0.5) * (W - 2 * PAD_X)) / n.value;
const y = (st: number) => H / 2 - (st / range.value) * (H / 2 - PAD_Y);

const points = computed(() =>
  props.moras.map((m, i) => ({ i, kana: m.kana, st: m.st, x: x(i), y: m.st == null ? null : y(m.st) })),
);
const line = computed(() =>
  points.value.filter((p) => p.y != null).map((p) => `${p.x},${p.y}`).join(" "),
);
// expected pattern drawn as a faint step: H = +3 st, L = -3 st
const expected = computed(() => {
  const segW = (W - 2 * PAD_X) / n.value;
  return [...props.expectedHl].map((c, i) => ({
    x1: PAD_X + i * segW + 4,
    x2: PAD_X + (i + 1) * segW - 4,
    y: y(c === "H" ? 3 : -3),
    c,
  }));
});
const labels = computed(() =>
  Array.from({ length: n.value }, (_, i) => props.moras[i]?.kana ?? ""),
);
</script>

<template>
  <figure class="curve">
    <svg :viewBox="`0 0 ${W} ${H + 18}`" role="img" aria-label="Pitch curve per mora">
      <line :x1="PAD_X" :x2="W - PAD_X" :y1="y(0)" :y2="y(0)" class="axis" />
      <text :x="PAD_X - 6" :y="y(range) + 4" class="tick" text-anchor="end">+{{ range }}</text>
      <text :x="PAD_X - 6" :y="y(0) + 4" class="tick" text-anchor="end">0</text>
      <text :x="PAD_X - 6" :y="y(-range) + 4" class="tick" text-anchor="end">−{{ range }}</text>
      <g class="expected">
        <line v-for="(e, i) in expected" :key="'e' + i" :x1="e.x1" :x2="e.x2" :y1="e.y" :y2="e.y" />
        <line
          v-for="(e, i) in expected.slice(1)"
          :key="'v' + i"
          :x1="expected[i].x2"
          :x2="e.x1"
          :y1="expected[i].y"
          :y2="e.y"
        />
      </g>
      <polyline :points="line" class="learner" />
      <g v-for="p in points" :key="p.i">
        <circle v-if="p.y != null" :cx="p.x" :cy="p.y" r="4.5" class="dot" />
        <text v-if="p.st != null" :x="p.x" :y="(p.y ?? 0) - 9" class="val" text-anchor="middle">
          {{ p.st > 0 ? "+" : "" }}{{ p.st.toFixed(1) }}
        </text>
      </g>
      <text v-for="(k, i) in labels" :key="'k' + i" :x="x(i)" :y="H + 12" class="kana" text-anchor="middle">
        {{ k }}
      </text>
    </svg>
    <figcaption>
      <span class="sw learner-sw"></span> your pitch (semitones vs. your median)
      <span class="sw expected-sw"></span> expected {{ expectedHl }}
    </figcaption>
  </figure>
</template>

<style scoped>
.curve { margin: 0; }
svg { width: 100%; max-width: 480px; display: block; }
.axis { stroke: var(--line); stroke-dasharray: 3 4; }
.tick { font-size: 10px; fill: var(--muted); }
.expected line { stroke: var(--accent); stroke-width: 10; stroke-linecap: round; opacity: 0.18; }
.learner { fill: none; stroke: var(--ink); stroke-width: 2.5; stroke-linejoin: round; }
.dot { fill: var(--ink); }
.val { font-size: 10px; fill: var(--muted); }
.kana { font-size: 14px; fill: var(--ink); font-family: var(--jp); }
figcaption { font-size: 12px; color: var(--muted); display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.sw { display: inline-block; width: 18px; height: 4px; border-radius: 2px; }
.learner-sw { background: var(--ink); }
.expected-sw { background: var(--accent); opacity: 0.35; height: 8px; }
</style>
