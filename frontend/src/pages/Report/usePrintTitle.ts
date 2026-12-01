// pages/Report/usePrintTitle.ts — 인쇄하는 동안만 문서 제목(document.title)을 바꿈
// 왜: 브라우저 인쇄 창에서 "PDF로 저장"하면 문서 제목이 파일 이름이 됨. 앱 제목 그대로면 리포트끼리 이름이 같아짐
// "PDF로 저장" 버튼이든 Ctrl+P든 같은 이벤트(beforeprint)가 와서 둘 다 처리됨. 인쇄 창을 닫으면(afterprint) 되돌림
import { useEffect } from 'react';

export function usePrintTitle(title: string) {
  useEffect(() => {
    let saved: string | null = null;
    function handleBeforePrint() {
      // 내보내기 창(ExportDialog)이 인쇄하는 중이면 그쪽이 정한 파일 이름을 그대로 둠
      if (document.body.dataset.exporting !== undefined) return;
      saved = document.title;
      document.title = title;
    }
    function handleAfterPrint() {
      if (saved === null) return;
      document.title = saved;
      saved = null;
    }
    window.addEventListener('beforeprint', handleBeforePrint);
    window.addEventListener('afterprint', handleAfterPrint);
    return () => {
      handleAfterPrint(); // 인쇄 창이 떠 있는 채로 화면을 떠나도 제목이 남지 않게
      window.removeEventListener('beforeprint', handleBeforePrint);
      window.removeEventListener('afterprint', handleAfterPrint);
    };
  }, [title]);
}
