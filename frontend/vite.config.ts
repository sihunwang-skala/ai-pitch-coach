// vite.config.ts — @/ 별칭과 /api 요청을 Spring으로, /qa/ws(질의응답 음성)를 음성 서버로 넘기는 설정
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
      // 질의응답 음성(WebSocket). 내 컴퓨터에서 음성 서버(ai/qa-lab)를 8090에 띄웠을 때 씀 — 배포에서는 인그레스가 넘김
      '/qa/ws': { target: 'ws://localhost:8090', ws: true },
    },
  },
});
