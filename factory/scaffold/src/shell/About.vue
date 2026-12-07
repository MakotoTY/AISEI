<script setup lang="ts">
import { onMounted, ref } from "vue";
import { config } from "../app.config";
import type { AppManifest } from "./types";

const manifest = ref<AppManifest | null>(null);
onMounted(async () => {
  try {
    const r = await fetch("content/app.json");
    if (r.ok) manifest.value = await r.json();
  } catch {
    /* credits stay hidden only if the manifest is missing */
  }
});
</script>

<template>
  <section class="about">
    <h2>About {{ config.title }}</h2>
    <p>
      This app was built by the AISEI factory from skill modules
      <template v-if="manifest">(<code>{{ manifest.modules.join(", ") }}</code>, run <code>{{ manifest.run_id }}</code>)</template>.
    </p>

    <h3>Privacy</h3>
    <p class="privacy">Learner recordings are not stored and are never sent to any external service.</p>

    <h3>Credits</h3>
    <ul v-if="manifest" class="credits">
      <li v-for="c in manifest.credits" :key="c.name">
        <strong class="jp">{{ c.name }}</strong>
        <template v-if="c.license"> ({{ c.license }})</template>
        <template v-if="c.text"> — {{ c.text }}</template>
        <template v-if="c.url"> · <a :href="c.url" target="_blank" rel="noopener">{{ c.url }}</a></template>
      </li>
      <li><strong>Vue</strong> and <strong>Vite</strong> — this front end</li>
    </ul>
  </section>
</template>

<style scoped>
.about { max-width: 760px; background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 8px 26px 22px; }
h2 { margin-bottom: 6px; }
h3 { margin: 22px 0 6px; font-size: 15px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; }
.privacy { font-weight: 600; }
.credits { padding-left: 18px; display: grid; gap: 10px; line-height: 1.55; }
a { color: var(--accent-ink); }
</style>
