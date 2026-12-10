import { defineConfig } from "vitest/config";

import { readPort } from "./readPort.ts";

export default defineConfig({
  server: {
    port: readPort("WEB_PORT"),
    strictPort: true,
    proxy: { "/api": `http://localhost:${String(readPort("API_PORT"))}` },
  },
  test: { environment: "jsdom", unstubGlobals: true },
});
