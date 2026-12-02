import "@testing-library/jest-dom/vitest";

// Node 22+ ships its own (file-backed, here unconfigured) localStorage global, which hides the test DOM's.
// Use the DOM's storage so the page is tested against what a browser gives it.
const dom = (globalThis as unknown as { jsdom?: { window: Window } }).jsdom;
if (dom) {
  Object.defineProperty(globalThis, "localStorage", { value: dom.window.localStorage, configurable: true });
}
