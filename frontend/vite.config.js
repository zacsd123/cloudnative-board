import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    // 로컬 개발(npm run dev)에서만 사용. 컨테이너에서는 nginx가 프록시한다.
    proxy: { '/api': 'http://localhost:8000' },
  },
})
