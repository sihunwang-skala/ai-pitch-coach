// pages/Qa/components/QaConnecting.tsx — 질의응답 연습 화면을 준비하는 동안의 회색 자리 (피그마 v4 '질의응답 연습 · 연결 중 (회색)')
// 연습 카드가 들어갈 자리를 같은 크기의 회색 막대로 — 준비가 끝나면 그 자리에 그대로 들어와 화면이 안 흔들림
// 회차 목록을 받는 동안(잠겼는지 아직 모름)과 마이크를 확인하는 동안 보여 줌. 막대의 크기는 피그마 값 그대로
import skeleton from '@/styles/skeleton.module.css';
import page from '../QaPage.module.css';
import styles from './QaConnecting.module.css';

export function QaConnecting() {
  return (
    // 회색 자리는 읽어 줄 글이 없어서 상태만 따로 알림
    <div className={styles.wrap} role="status" aria-label="질의응답 연습 화면을 준비하고 있어요">
      {/* 연습 카드: 제목과 안내 한 줄 · 오른쪽 남은 시간 · 가운데 큰 칸(동그라미와 평가위원 이름표) · 아래 가운데 동그란 버튼 */}
      <div className={page.card} aria-hidden="true">
        <div className={page.cardHead}>
          <div className={page.headText}>
            <span className={`${skeleton.bone} ${styles.title}`} />
            <span className={`${skeleton.bone} ${styles.hint}`} />
          </div>
          <span className={`${skeleton.bone} ${styles.time}`} />
        </div>
        <span className={`${skeleton.bone} ${styles.stage}`} />
        {/* 아래 줄: 가운데 동그란 버튼 자리 */}
        <div className={page.buttons}>
          <span />
          <span className={`${skeleton.bone} ${styles.button}`} />
          <span />
        </div>
      </div>
    </div>
  );
}
