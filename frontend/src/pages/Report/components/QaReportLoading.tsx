// pages/Report/components/QaReportLoading.tsx — 질의응답 리포트 탭의 '리포트 만드는 중' (발표 리포트의 ReportLoading과 같은 모양)
// 맨 위 카드: '리포트 만드는 중' + 그동안 할 일 버튼 / 그 아래: 질의응답 리포트 카드들이 들어갈 자리를 회색으로 (빛이 지나감)
// 마지막 연습의 답을 채점하는 동안(GRADING) 보여 줌. 채점이 끝나면 QaReportPage가 리포트로 바꿈
// 회색 자리의 배치는 피그마 v5 '질의응답 리포트 · 채점 중 (GRADING)': 평가위원 카드 여섯 → 이번 질의응답 전체 → 질문과 꼬리질문 →
// 답하지 못한 질문 → 다음 연습에 다시 나오는 질문
import { useNavigate } from 'react-router';
import { isQaLocked } from '@/pages/Qa/qaLock';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import skeleton from '@/styles/skeleton.module.css';
import styles from './ReportLoading.module.css';

const EVALUATOR_CARDS = 6; // 평가위원 카드 수 (피그마 v5: 사업 · 기술 · 보안 · 가격 · 인력 · 외부)
const STAT_TILES = 5; // 맞음 · 부분 맞음 · 틀림 · 모름 · 평균 답변 시간
const QUESTION_ROWS = 6; // 왼쪽 질문 목록에 그릴 줄 수
// 오른쪽 대화: 질문(왼쪽 말풍선) → 답변(오른쪽 말풍선)을 번갈아
const TALK_BUBBLES: { side: 'left' | 'right'; width: string }[] = [
  { side: 'left', width: '46%' },
  { side: 'right', width: '72%' },
  { side: 'left', width: '58%' },
  { side: 'right', width: '64%' },
  { side: 'left', width: '50%' },
  { side: 'right', width: '40%' },
];

export function QaReportLoading({ proposalId }: { proposalId: number }) {
  const navigate = useNavigate();
  const { data: attempts } = useAttemptsQuery(proposalId);
  // 분석까지 끝난 회차가 없으면 질의응답 연습은 잠겨 있어서 버튼을 끔 (ReportLoading · 헤더 메뉴의 자물쇠와 같은 기준)
  const qaLocked = isQaLocked(attempts);

  return (
    <div className={styles.page}>
      <section className={styles.progress} aria-labelledby="qa-report-loading-title">
        <div className={styles.progressTitle}>
          <h2 id="qa-report-loading-title" className={styles.title}>
            리포트 만드는 중
          </h2>
          <p className={styles.sub}>마지막 연습의 답변을 채점하고 있어요.</p>
        </div>

        <div className={styles.actions}>
          <button
            type="button"
            className={shared.outline}
            disabled={qaLocked}
            onClick={() => navigate(paths.qa(proposalId))}
          >
            질의응답 연습하기
          </button>
          <button
            type="button"
            className={shared.outline}
            onClick={() => navigate(paths.script(proposalId))}
          >
            스크립트 다듬기
          </button>
        </div>
      </section>

      <QaReportSkeleton />
    </div>
  );
}

// 질의응답 리포트 카드 자리 — 글 없이 회색 막대만, 빛이 비스듬히 지나가며 일렁임. 화면을 읽어 주는 프로그램에는 숨김
export function QaReportSkeleton() {
  return (
    <div className={styles.skeleton} aria-hidden="true">
      {/* 평가위원별로 보면: 제목 → 위원 카드 셋 (이름 줄 · 잘한 점과 아쉬운 점 상자 · 멈춤과 군말 줄) */}
      <div className={styles.card}>
        <span className={`${skeleton.bone} ${styles.boneTitle}`} />
        <div className={styles.evaluatorRow}>
          {Array.from({ length: EVALUATOR_CARDS }, (_, key) => (
            <div key={key} className={styles.evaluatorCard}>
              <div className={styles.cardHead}>
                <span className={`${skeleton.bone} ${styles.boneAvatar}`} />
                <span className={`${skeleton.bone} ${styles.boneTitle}`} />
                <span className={`${skeleton.bone} ${styles.boneHint} ${styles.boneHintShort}`} />
              </div>
              <span className={`${skeleton.bone} ${styles.boneShort}`} />
              <div className={styles.evaluatorBody}>
                <span className={`${skeleton.bone} ${styles.boneChip}`} />
                <span className={`${skeleton.bone} ${styles.boneLine}`} />
                <span className={`${skeleton.bone} ${styles.boneShort}`} />
                <span className={`${skeleton.bone} ${styles.boneChip}`} />
                <span className={`${skeleton.bone} ${styles.boneLine}`} />
              </div>
              <span className={`${skeleton.bone} ${styles.boneShort}`} />
            </div>
          ))}
        </div>
      </div>

      {/* 이번 질의응답 전체: 제목 → 숫자 칸 다섯 */}
      <div className={styles.card}>
        <span className={`${skeleton.bone} ${styles.boneTitle}`} />
        <div className={styles.statRow}>
          {Array.from({ length: STAT_TILES }, (_, key) => (
            <div key={key} className={styles.statTile}>
              <span className={`${skeleton.bone} ${styles.boneShort}`} />
              <span className={`${skeleton.bone} ${styles.boneNumber}`} />
              <span className={`${skeleton.bone} ${styles.boneLine}`} />
            </div>
          ))}
        </div>
      </div>

      {/* 질문과 꼬리질문: 왼쪽 질문 목록 + 오른쪽 대화(말풍선) */}
      <div className={styles.card}>
        <div className={styles.cardHead}>
          <span className={`${skeleton.bone} ${styles.boneTitle}`} />
          <span className={`${skeleton.bone} ${styles.boneHint}`} />
        </div>
        <div className={styles.talkRow}>
          <div className={styles.questionList}>
            {Array.from({ length: QUESTION_ROWS }, (_, key) => (
              <div key={key} className={styles.problem}>
                <span className={`${skeleton.bone} ${styles.boneNo}`} />
                <div className={styles.problemText}>
                  <span className={`${skeleton.bone} ${styles.boneLine}`} />
                  <span className={`${skeleton.bone} ${styles.boneShort}`} />
                </div>
                <span className={`${skeleton.bone} ${styles.boneTag}`} />
              </div>
            ))}
          </div>
          <div className={styles.talk}>
            <span className={`${skeleton.bone} ${styles.boneLine}`} />
            {TALK_BUBBLES.map((bubble, key) => (
              <span
                key={key}
                className={`${skeleton.bone} ${styles.boneBubble} ${
                  bubble.side === 'right' ? styles.boneBubbleRight : ''
                }`}
                style={{ width: bubble.width }}
              />
            ))}
            <span className={`${skeleton.bone} ${styles.boneBlock}`} />
          </div>
        </div>
      </div>

      {/* 답하지 못한 질문 · 다음 회차에서 다시 연습: 제목 줄 + 질문 두 줄 */}
      <div className={styles.card}>
        <div className={styles.cardHead}>
          <span className={`${skeleton.bone} ${styles.boneLine} ${styles.boneHalf}`} />
          <span className={`${skeleton.bone} ${styles.boneButton} ${styles.boneButtonEnd}`} />
        </div>
        <span className={`${skeleton.bone} ${styles.boneRow}`} />
        <span className={`${skeleton.bone} ${styles.boneRow}`} />
      </div>

      {/* 다음 연습에 다시 나오는 질문: 제목 줄 + 질문 세 줄 */}
      <div className={styles.card}>
        <span className={`${skeleton.bone} ${styles.boneLine} ${styles.boneHalf}`} />
        <span className={`${skeleton.bone} ${styles.boneRow}`} />
        <span className={`${skeleton.bone} ${styles.boneRow}`} />
        <span className={`${skeleton.bone} ${styles.boneRow}`} />
      </div>
    </div>
  );
}
