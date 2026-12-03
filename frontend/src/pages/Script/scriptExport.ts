// pages/Script/scriptExport.ts — '스크립트 내보내기': PDF(브라우저 인쇄 창 → PDF로 저장) 또는 글 파일(.txt)
import type { ScriptSlide } from '@/types/api';
import { formatDuration } from '@/utils/duration';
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

function escapeHtml(text: string): string {
  return text
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

// PDF로 찍을 문서 (장마다 제목 줄 + 예상 시간 + 글). 앱 화면과 따로 그려서 어느 화면 상태에서도 같은 결과
export function buildExportHtml(title: string, slides: ScriptSlide[]): string {
  const sections = slides
    .map((slide) => {
      const body =
        slide.text.trim() === ''
          ? '<p class="empty">(비어 있음)</p>'
          : `<p class="text">${escapeHtml(slide.text)}</p>`;
      return `<section><h2>${escapeHtml(getSlideHeading(slide))}<span>예상 ${formatDuration(
        slide.estimatedSec,
      )}</span></h2>${body}</section>`;
    })
    .join('');
  return `<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>${escapeHtml(title)}</title>
<style>
@page { size: A4; margin: 16mm; }
body { font-family: Pretendard, 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif; color: #111; line-height: 1.7; }
h1 { font-size: 20px; margin: 0 0 16px; }
section { break-inside: avoid; padding: 12px 0; border-top: 1px solid #ddd; }
h2 { display: flex; justify-content: space-between; font-size: 14px; margin: 0 0 6px; }
h2 span { font-weight: 400; color: #666; font-size: 12px; }
.text { white-space: pre-wrap; margin: 0; font-size: 13px; }
.empty { margin: 0; color: #999; font-size: 13px; }
</style></head><body><h1>${escapeHtml(title)}</h1>${sections}</body></html>`;
}

// 숨긴 틀(iframe)에 문서를 넣고 인쇄 창을 엶 → 사용자가 'PDF로 저장'을 고름. 문서 제목이 PDF 파일 이름이 됨
// 인쇄 창이 닫히면(afterprint) 틀을 지움 (인쇄 창이 열려 있는 동안 지우면 미리보기가 깨지는 브라우저가 있어서 시간으로는 안 지움)
const FRAME_ATTR = 'data-script-print'; // 지난번에 남은 인쇄용 틀을 찾는 표시

export function printAsPdf(title: string, slides: ScriptSlide[]) {
  // afterprint를 안 보내는 브라우저(일부 사파리)에서 남은 틀을 먼저 지움 (#306 승민 님·은주 님)
  document.querySelectorAll(`iframe[${FRAME_ATTR}]`).forEach((old) => old.remove());
  const frame = document.createElement('iframe');
  frame.setAttribute(FRAME_ATTR, '');
  frame.setAttribute('aria-hidden', 'true');
  frame.style.position = 'fixed';
  frame.style.width = '0';
  frame.style.height = '0';
  frame.style.border = '0';
  document.body.appendChild(frame);
  const remove = () => frame.remove();
  const view = frame.contentWindow;
  if (view === null) {
    remove();
    return;
  }
  view.document.open();
  view.document.write(buildExportHtml(title, slides));
  view.document.close();
  view.addEventListener('afterprint', remove, { once: true });
  // 글꼴·배치가 끝난 뒤에 인쇄 (바로 부르면 빈 장이 찍히는 브라우저가 있음)
  setTimeout(() => {
    view.focus();
    view.print();
  }, 100);
}
