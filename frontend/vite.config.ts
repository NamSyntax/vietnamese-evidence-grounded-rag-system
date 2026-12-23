import { cpSync } from 'node:fs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Keep character maps and decoders available without contacting a CDN.
for (const folder of ['cmaps', 'iccs', 'standard_fonts', 'wasm', 'LICENSE']) {
  cpSync('node_modules/pdfjs-dist/' + folder, 'public/assets/pdfjs/' + folder, { recursive: true })
}

export default defineConfig({
  plugins: [react()],
  build: { license: { fileName: 'assets/licenses.md' } },
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
})
