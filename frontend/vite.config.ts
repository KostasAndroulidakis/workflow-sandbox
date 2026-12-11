import { defineConfig } from "vite";

import { readPort } from "./readPort.ts";

// Only the development server needs the ports, so `vite build` runs without them.
export default defineConfig(({ command }) =>
  command === "serve"
    ? {
        server: {
          port: readPort("WEB_PORT"),
          strictPort: true,
          proxy: { "/api": `http://localhost:${String(readPort("API_PORT"))}` },
        },
      }
    : {},
);
