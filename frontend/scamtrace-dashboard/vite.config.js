import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Windows reserved 5165-5264 on this machine, which blocks Vite's default 5173.
    host: "127.0.0.1",
    port: 5300,
    strictPort: true,
  },
})
