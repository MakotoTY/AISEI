<script setup lang="ts">
import { config } from "../app.config";
</script>

<template>
  <header class="top">
    <RouterLink to="/" class="brand">AI<span>SEI</span> <small>{{ config.subtitle }}</small></RouterLink>
    <nav>
      <RouterLink v-for="n in config.nav" :key="n.to" :to="n.to" exact-active-class="on">{{ n.label }}</RouterLink>
      <RouterLink to="/about" active-class="on">About</RouterLink>
    </nav>
  </header>
  <main class="wrap">
    <RouterView />
  </main>
</template>

<style>
:root {
  --bg: #f6f5f1; --panel: #ffffff; --line: #e2dfd6; --ink: #1f2328; --muted: #6b6f76;
  --accent: #e0a100; --accent-soft: #fff4d1; --accent-ink: #8a5d00;
  --pass: #1f9d55; --fail: #d64545;
  --jp: "Hiragino Sans", "Yu Gothic UI", "Meiryo", "Noto Sans JP", sans-serif;
  color-scheme: light;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #111317; --panel: #1a1d23; --line: #2b2f38; --ink: #e9ebef; --muted: #959cab;
    --accent: #ffc53d; --accent-soft: #3a2f12; --accent-ink: #ffd36b;
    --pass: #3ecf8e; --fail: #ff6b6b;
    color-scheme: dark;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
.jp { font-family: var(--jp); }
.mono { font-family: ui-monospace, "Cascadia Mono", Consolas, monospace; }
code { font-family: ui-monospace, Consolas, monospace; font-size: 0.92em; }
.top { display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  padding: 14px 24px; border-bottom: 1px solid var(--line); background: var(--panel); }
.brand { font-size: 20px; font-weight: 800; color: var(--ink); text-decoration: none; letter-spacing: 0.02em; }
.brand span { color: var(--accent); }
.brand small { font-size: 13px; font-weight: 500; color: var(--muted); margin-left: 6px; }
.top nav { display: flex; gap: 6px; }
.top nav a { color: var(--ink); text-decoration: none; padding: 6px 12px; border-radius: 8px; font-weight: 600; font-size: 14px; }
.top nav a:hover { background: var(--bg); }
.top nav a.on { background: var(--accent-soft); color: var(--accent-ink); }
.wrap { max-width: 1100px; margin: 0 auto; padding: 22px 16px 48px; }
.btn { border: 0; border-radius: 10px; padding: 10px 18px; font: 600 15px system-ui, sans-serif; cursor: pointer; }
.btn:disabled { opacity: 0.55; cursor: default; }
.btn.secondary { background: var(--bg); color: var(--ink); border: 1px solid var(--line); }
.btn.record { background: var(--fail); color: #fff; }
.btn.record.live { animation: pulse 1s infinite; }
@keyframes pulse { 50% { opacity: 0.65; } }
.banner { padding: 10px 14px; border-radius: 10px; margin: 0 0 14px; }
.banner.error { background: color-mix(in srgb, var(--fail) 12%, transparent); border: 1px solid var(--fail); }
</style>
