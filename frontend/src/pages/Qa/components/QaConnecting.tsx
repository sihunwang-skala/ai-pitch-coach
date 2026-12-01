// pages/Qa/components/QaConnecting.tsx — 질의응답 연습 화면을 준비하는 동안의 회색 자리 (피그마 v4 '질의응답 연습 · 연결 중 (회색)')
// 평가위원 줄과 연습 카드가 들어갈 자리를 같은 크기의 회색 막대로 — 준비가 끝나면 그 자리에 그대로 들어와 화면이 안 흔들림
// 회차 목록을 받는 동안(잠겼는지 아직 모름)과 마이크를 확인하는 동안 보여 줌. 막대의 크기는 피그마 값 그대로
import skeleton from '@/styles/skeleton.module.css';
import { EVALUATORS } from '../qaConfig';
import page from '../QaPage.module.css';
import styles from './QaConnecting.module.css';

export function QaConnecting() {
  return (
    // 회색 자리는 읽어 줄 글이 없어서 상태만 따로 알림
    <div className={styles.wrap} role="status" aria-label="질의응답 연습 화면을 준비하고 있어요">
      {/* 평가위원 줄: 'AI 평가위원' 글 · 위원 넷 · 오른쪽 남은 시간 */}
      <div className={page.bar} aria-hidden="true">
        <span className={`${skeleton.bone} ${styles.label}`} />
        <div className={styles.chips}>
          {EVALUATORS.map((item) => (
            <span key={item.key} className={`${skeleton.bone} ${styles.chip}`} />
          ))}
        </div>
        <span className={`${skeleton.bone} ${styles.time}`} />
      </div>

      {/* 연습 카드: 제목 · 가운데 큰 칸(시간과 소리 막대) · 아래 왼쪽 마이크 상태 두 줄과 오른쪽 버튼 */}
      <div className={page.card} aria-hidden="true">
        <div className={page.cardHead}>
          <span className={`${skeleton.bone} ${styles.title}`} />
        </div>
        <span className={`${skeleton.bone} ${styles.stage}`} />
        <div className={page.buttons}>
          <div className={styles.lines}>
            <span className={`${skeleton.bone} ${styles.line}`} />
            <span className={`${skeleton.bone} ${styles.lineShort}`} />
          </div>
          <span className={`${skeleton.bone} ${styles.button}`} />
        </div>
      </div>
    </div>
  );
}
