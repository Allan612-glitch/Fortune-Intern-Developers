// Build and serve this isolated fixture before running certificate_browser.py.
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({ plugins: [react(), tailwindcss()], build: {
  outDir: process.env.CERTIFICATE_CHECK_BUILD_DIR || "/tmp/fin-certificate-check",
  rollupOptions: { input: "tests/certificate-check.html" },
} });
