import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Relative base so the built site works from GitHub Pages project paths.
export default defineConfig({
  plugins: [react()],
  base: './',
});
