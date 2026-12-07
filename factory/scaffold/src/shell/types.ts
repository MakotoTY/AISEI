export interface NavLink {
  to: string;
  label: string;
}

export interface AppConfig {
  title: string;
  subtitle: string;
  nav: NavLink[];
}

// public/content/app.json, written by the factory (not by the build agent)
export interface AppManifest {
  app_id: string;
  run_id: string;
  modules: string[];
  credits: { name: string; license?: string; url?: string; text?: string }[];
}
