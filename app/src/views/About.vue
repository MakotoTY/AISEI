<script setup lang="ts">
import { onMounted, ref } from "vue";
import { loadSettings } from "../api";

// Character credits the factory used for this build (e.g. "VOICEVOX:No.7").
const voices = ref<string[]>(["VOICEVOX:No.7"]);
onMounted(async () => {
  try {
    const s = await loadSettings();
    const vv = (s.credits ?? []).filter((c) => c.startsWith("VOICEVOX:"));
    voices.value = [...new Set(["VOICEVOX:No.7", ...vv])];
  } catch {
    /* keep the default credit */
  }
});
</script>

<template>
  <section class="about">
    <h2>About AISEI</h2>
    <p>
      AISEI (AI + Sensei) is a software factory that builds a personal teacher app for one learner. This practice
      app is the fixed base template; the factory swaps in the word list, model audio and settings for each learner.
      Today's example is Japanese (Tokyo-style) pitch accent.
    </p>

    <h3>Privacy</h3>
    <p class="privacy">Learner recordings are not stored and are never sent to any external service.</p>

    <h3>Credits</h3>
    <ul class="credits">
      <li>
        <strong>Model voice:</strong>
        <span v-for="v in voices" :key="v" class="jp">{{ v }}</span>
      </li>
      <li>
        <strong>Kanjium</strong> (CC BY-SA 4.0) —
        "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to
        EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database."
        <a href="https://github.com/mifunetoshiro/kanjium" target="_blank" rel="noopener">github.com/mifunetoshiro/kanjium</a>
        · License: Creative Commons Attribution-ShareAlike 4.0 (CC BY-SA 4.0)
      </li>
      <li><strong>pydomino</strong> (MIT) — phoneme alignment</li>
      <li><strong>parselmouth</strong> / <strong>Praat</strong> — pitch (F0) extraction</li>
      <li><strong>FastAPI</strong> — scoring server</li>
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
.credits span + span::before { content: ", "; }
a { color: var(--accent-ink); }
</style>
