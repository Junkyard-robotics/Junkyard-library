import { defineConfig } from "astro/config";

// The site is served from a sub-path on a project preview host. Set
// JUNKYARD_SITE_URL and JUNKYARD_BASE in the deployment; the defaults work on localhost.
export default defineConfig({
  site: process.env.JUNKYARD_SITE_URL || undefined,
  base: process.env.JUNKYARD_BASE || "/",
  trailingSlash: "always",
  build: { format: "directory" },
  devToolbar: { enabled: false },
});
