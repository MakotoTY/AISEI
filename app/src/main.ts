import { createApp } from "vue";
import { createRouter, createWebHashHistory } from "vue-router";
import App from "./App.vue";
import Practice from "./views/Practice.vue";
import About from "./views/About.vue";

// Hash history so the FastAPI static mount needs no SPA fallback; /factory is a server page.
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: "/", component: Practice },
    { path: "/about", component: About },
  ],
});

createApp(App).use(router).mount("#app");
