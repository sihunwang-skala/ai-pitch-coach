// pages/Script/scriptExport.ts — '스크립트 내보내기': 모든 장의 글을 글 파일(.txt) 하나로 내려받기
import type { ScriptSlide } from '@/types/api';
import { getSlideHeading } from './scriptSlides';

// 파일에 넣을 글. 장마다 '[7장 · 구축 방식]' 한 줄 + 그 장의 글, 장 사이는 한 줄 띄움
export function buildExportText(slides: ScriptSlide[]): string {
  return slides.map((slide) => `[${getSlideHeading(slide)}]\n${slide.text}`).join('\n\n');
}

// 글을 파일로 내려받게 함 (브라우저가 '다운로드'에 저장)
export function downloadText(fileName: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName;
  link.click();
  // 바로 지우면 일부 브라우저에서 내려받기가 취소될 수 있어서 한 박자 뒤에 지움
  setTimeout(() => URL.revokeObjectURL(url));
}
