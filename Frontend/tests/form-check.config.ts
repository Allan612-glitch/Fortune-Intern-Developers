// Build the isolated browser fixture, then serve the output directory for application_forms_browser.py.
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({ plugins: [react(), tailwindcss()], build: {
  outDir: process.env.FORM_CHECK_BUILD_DIR || "/tmp/fin-application-form-check",
  rollupOptions: { input: "tests/form-check.html" },
} });
