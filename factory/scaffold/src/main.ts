// Shell entry. Do not edit in generated apps: the factory writes routes.ts, app.config.ts and screens/.
import { createApp } from "vue";
import { createRouter, createWebHashHistory } from "vue-router";
import App from "@shell/App.vue";
import About from "@shell/About.vue";
import { routes } from "./routes";

const router = createRouter({
  history: createWebHashHistory(),
  routes: [...routes, { path: "/about", component: About }],
});

createApp(App).use(router).mount("#app");
