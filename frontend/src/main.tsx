// src/main.tsx — QueryClientProvider와 라우터로 앱 전체를 감싸기
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { verifySession } from '@/lib/session';
import { SessionApp } from './SessionApp';
import '@/styles/tokens.css';
import '@/styles/reset.css';
import '@/styles/motion.css';
import '@/styles/print.css';

// 저장해 둔 로그인의 서버 쿠키가 아직 살아 있는지 확인 (만료됐으면 로그인을 지움 → 로그인 화면으로)
void verifySession();

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <SessionApp />
  </StrictMode>,
);
