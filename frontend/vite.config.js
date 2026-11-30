import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'

// En desarrollo, Vite reenvía /api a Django (Docker). El puerto de Django sale de APP_PORT
// en el .env de la carpeta del proyecto (8000 si no está), así funciona en todas las PC.
// El navegador ve un solo origen (localhost:5173): la sesión y el CSRF de Django funcionan sin CORS.
export default defineConfig(({ mode }) => {
  const raiz = fileURLToPath(new URL('..', import.meta.url))
  const puerto = loadEnv(mode, raiz, '').APP_PORT || '8000'
  return {
    plugins: [react()],
    server: {
      port: 5173,
      strictPort: true,
      proxy: {
        '/api': { target: `http://localhost:${puerto}`, changeOrigin: false },
      },
    },
  }
})
