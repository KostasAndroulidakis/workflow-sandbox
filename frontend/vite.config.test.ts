import { expect, test, vi } from "vitest";

import viteConfig from "./vite.config.ts";

const TEST_WEB_PORT = 5199;
const TEST_API_PORT = 8099;

function unsetPorts(): void {
  vi.stubEnv("WEB_PORT", undefined);
  vi.stubEnv("API_PORT", undefined);
}

test("build configuration needs no ports", () => {
  unsetPorts();
  expect(viteConfig({ command: "build", mode: "production" })).toEqual({});
});

test("development server reads its ports from the environment", () => {
  vi.stubEnv("WEB_PORT", String(TEST_WEB_PORT));
  vi.stubEnv("API_PORT", String(TEST_API_PORT));
  expect(viteConfig({ command: "serve", mode: "development" }).server).toEqual({
    port: TEST_WEB_PORT,
    strictPort: true,
    proxy: { "/api": `http://localhost:${String(TEST_API_PORT)}` },
  });
});

test("development server refuses to start without its ports", () => {
  unsetPorts();
  expect(() => viteConfig({ command: "serve", mode: "development" })).toThrow("WEB_PORT is not set");
});
