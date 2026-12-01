// vite.config.ts — @/ 별칭과 /api 요청을 Spring으로, /qa(질의응답 음성 WebSocket)를 음성 서버로 넘기는 설정
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath, URL } from 'node:url';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    proxy: {
      '/api': 'http://localhost:8080', // Spring 포트는 승민님께 확인
      // 질의응답 음성 서버(ai/qa-lab). Spring과 겹치지 않게 QA_PORT=8090으로 켬
      '/qa': { target: 'http://localhost:8090', ws: true },
    },
  },
});