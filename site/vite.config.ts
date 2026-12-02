/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// base "./": the site is served from https://<user>.github.io/jobwatch/, so every asset path stays relative.
export default defineConfig({
  base: "./",
  plugins: [react()],
  test: { environment: "jsdom", setupFiles: ["./src/test-setup.ts"] },
});
