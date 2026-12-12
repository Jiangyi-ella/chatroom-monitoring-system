import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 产物默认输出到 dist/，复制到 ../frontend/ 即可被后端挂载
export default defineConfig({
  plugins: [react()],
  base: './',
  build: {
    outDir: 'dist',
    assetsDir: 'assets',
    sourcemap: false,
  },
})
