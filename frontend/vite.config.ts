import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          "vendor-maplibre": ["maplibre-gl"],
          "vendor-three": ["three"],
          "vendor-echarts": ["echarts"],
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
  },
});
