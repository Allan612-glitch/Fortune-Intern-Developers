import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({plugins:[react(),tailwindcss()],build:{outDir:process.env.PROFILE_CHECK_BUILD_DIR || "/tmp/fin-profile-library-check",rollupOptions:{input:"tests/profile-library-check.html"}}});
