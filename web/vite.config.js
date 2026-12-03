import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En desarrollo (npm run dev, puerto 5173) el frontend llama directamente a
// http://localhost:8001 y :8002 (ver .env.development) -> ejercita CORS limitado a este origen.
// En Docker/Kubernetes usa rutas relativas /api/... (nginx o Ingress enrutan).
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, strictPort: true },
  build: { sourcemap: false, chunkSizeWarningLimit: 600 },
})
