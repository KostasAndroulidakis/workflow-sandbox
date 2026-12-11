// Node's globals must not reach the browser code: once they do, the directive below is unused and tsc fails.
// @ts-expect-error -- `process` is a Node global, unknown in the browser.
export type NodeProcess = typeof process;
