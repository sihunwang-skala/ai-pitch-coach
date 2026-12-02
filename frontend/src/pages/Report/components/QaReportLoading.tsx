// pages/Report/components/QaReportLoading.tsx — 질의응답 리포트 탭의 '리포트 만드는 중' (발표 리포트의 ReportLoading과 같은 모양)
// 맨 위 카드: '리포트 만드는 중' + 그동안 할 일 버튼 / 그 아래: 질의응답 리포트 카드들이 들어갈 자리를 회색으로 (빛이 지나감)
// 마지막 연습의 답을 채점하는 동안(GRADING) 보여 줌. 채점이 끝나면 QaReportPage가 리포트로 바꿈
// 회색 자리의 배치는 피그마 v5 '질의응답 리포트 · 채점 중 (GRADING)': 평가위원 카드 여섯 → 이번 질의응답 전체 →
// 질문과 꼬리질문 (그 카드 안에 답하지 못한 질문 · 다음 연습에 다시 나오는 질문)
import { useNavigate } from 'react-router';
import { isQaLocked } from '@/pages/Qa/qaLock';
import shared from '@/pages/Rehearsal/shared.module.css';
import { paths } from '@/paths';
import { useAttemptsQuery } from '@/queries/attempts';
import skeleton from '@/styles/skeleton.module.css';
import styles from './ReportLoading.module.css';

const EVALUATOR_CARDS = 6; // 평가위원 카드 수 (피그마 v5: 사업 · 기술 · 보안 · 가격 · 인력 · 외부). 마지막은 '평가하지 못함'처럼 상자 없이
const VERDICT_TILES = 4; // 맞음 · 부분 맞음 · 틀림 · 모름 (그 앞에 바탕 없는 '전체 질문')
const QUESTION_ROWS = 4; // 왼쪽 질문 목록 줄 수 — 셋째 줄은 고른 질문처럼 통째로 회색
const SELECTED_ROW = 2;
const LEGEND_BONES = 4; // 오른쪽 범례 (답변마다 · 맞음 · 부분 맞음 · 틀림 · 모름)
const MISSED_ROWS = 2; // 답하지 못한 질문
const COMING_ROWS = 3; // 다음 연습에 다시 나오는 질문
// 오른쪽 대화: [위원 머리글 → 질문 말풍선 + 동그라미] → 답변 말풍선 → 판정 칩 · 시간, 두 번
const TALK_TURNS: { ask: string; reply: string }[] = [
  { ask: '46%', reply: '68%' },
  { ask: '60%', reply: '58%' },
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
// 배치는 피그마 v5 수정본 '채점 중 (GRADING)': 답하지 못한 질문 · 다시 나오는 질문은 질문과 꼬리질문 카드 안
export function QaReportSkeleton() {
  return (
    <div className={styles.skeleton} aria-hidden="true">
      {/* 평가위원별로 보면: 제목 → 위원 카드 여섯 (이름 줄 · 질문 수 · 잘한 점과 아쉬운 점 상자) */}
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
              {key < EVALUATOR_CARDS - 1 && (
                <div className={styles.evaluatorBody}>
                  <span className={`${skeleton.bone} ${styles.boneChip} ${styles.bonePointChip}`} />
                  <span className={`${skeleton.bone} ${styles.boneLine}`} />
                  <span className={`${skeleton.bone} ${styles.boneLine}`} />
                  <span className={styles.boneDivider} />
                  <span className={`${skeleton.bone} ${styles.boneChip} ${styles.bonePointChip}`} />
                  <span className={`${skeleton.bone} ${styles.boneLine}`} />
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* 이번 질의응답 전체: 제목 → 바탕 없는 '전체 질문' + 판정 칸 넷 */}
      <div className={`${styles.card} ${styles.statCard}`}>
        <span className={`${skeleton.bone} ${styles.boneTitle}`} />
        <div className={styles.statRow}>
          <div className={`${styles.statTile} ${styles.statTilePlain}`}>
            <span className={`${skeleton.bone} ${styles.boneStatLabel}`} />
            <span className={styles.statValue}>
              <span className={`${skeleton.bone} ${styles.boneNumber}`} />
              <span className={`${skeleton.bone} ${styles.boneUnit}`} />
            </span>
          </div>
          {Array.from({ length: VERDICT_TILES }, (_, key) => (
            <div key={key} className={styles.statTile}>
              <span className={`${skeleton.bone} ${styles.boneStatLabel}`} />
              <span className={`${skeleton.bone} ${styles.boneNumber}`} />
            </div>
          ))}
        </div>
      </div>

      {/* 질문과 꼬리질문: 제목 · 범례 → 왼쪽 질문 목록 + 오른쪽 대화 → 답하지 못한 질문 → 다시 나오는 질문 */}
      <div className={styles.card}>
        <div className={styles.cardHead}>
          <span className={`${skeleton.bone} ${styles.boneTitle}`} />
          <span className={styles.legendBones}>
            {Array.from({ length: LEGEND_BONES }, (_, key) => (
              <span key={key} className={`${skeleton.bone} ${styles.boneLegendItem}`} />
            ))}
          </span>
        </div>
        <div className={styles.talkRow}>
          <div className={styles.questionList}>
            {Array.from({ length: QUESTION_ROWS }, (_, key) =>
              key === SELECTED_ROW ? (
                <span key={key} className={`${skeleton.bone} ${styles.boneSelected}`} />
              ) : (
                <div key={key} className={styles.problem}>
                  <span className={`${skeleton.bone} ${styles.boneNo}`} />
                  <div className={styles.problemText}>
                    <span className={`${skeleton.bone} ${styles.boneQuestion}`} />
                    <span className={`${skeleton.bone} ${styles.boneMeta}`} />
                    <span className={styles.followBones}>
                      <span className={`${skeleton.bone} ${styles.boneMeta}`} />
                      <span className={`${skeleton.bone} ${styles.boneDot}`} />
                      <span className={`${skeleton.bone} ${styles.boneDot}`} />
                    </span>
                  </div>
                  <span className={`${skeleton.bone} ${styles.boneTag}`} />
                </div>
              ),
            )}
          </div>
          <div className={styles.talk}>
            <div className={styles.cardHead}>
              <span className={`${skeleton.bone} ${styles.boneThreadTitle}`} />
              <span className={`${skeleton.bone} ${styles.boneHint}`} />
            </div>
            {TALK_TURNS.map((turn, key) => (
              <div key={key} className={styles.turn}>
                <span className={styles.askBones}>
                  <span className={`${skeleton.bone} ${styles.boneMini}`} />
                  <span className={`${skeleton.bone} ${styles.boneMeta}`} />
                </span>
                <span className={styles.askBones}>
                  <span
                    className={`${skeleton.bone} ${styles.boneBubble}`}
                    style={{ width: turn.ask }}
                  />
                  <span className={`${skeleton.bone} ${styles.boneAdd}`} />
                </span>
                <span
                  className={`${skeleton.bone} ${styles.boneBubble} ${styles.boneBubbleRight}`}
                  style={{ width: turn.reply }}
                />
                <span className={`${styles.askBones} ${styles.replyBones}`}>
                  <span className={`${skeleton.bone} ${styles.boneVerdict}`} />
                  <span className={`${skeleton.bone} ${styles.boneTime}`} />
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className={`${styles.panel} ${styles.panelMissed}`}>
          <div className={styles.cardHead}>
            <span className={styles.panelText}>
              <span className={`${skeleton.bone} ${styles.boneLine} ${styles.boneHalf}`} />
              <span className={`${skeleton.bone} ${styles.boneLine}`} />
            </span>
            <span className={`${skeleton.bone} ${styles.boneButton} ${styles.boneButtonEnd}`} />
          </div>
          {Array.from({ length: MISSED_ROWS }, (_, key) => (
            <PanelRow key={key} withCheck />
          ))}
        </div>

        <div className={styles.panel}>
          <span className={`${skeleton.bone} ${styles.boneLine} ${styles.boneHalf}`} />
          {Array.from({ length: COMING_ROWS }, (_, key) => (
            <PanelRow key={key} />
          ))}
        </div>
      </div>
    </div>
  );
}

// 답하지 못한 질문 · 다시 나오는 질문의 흰 줄: (체크 칸) · 질문과 작은 글 · 오른쪽 칩
function PanelRow({ withCheck = false }: { withCheck?: boolean }) {
  return (
    <div className={styles.panelRow}>
      {withCheck && <span className={`${skeleton.bone} ${styles.boneCheck}`} />}
      <span className={styles.panelText}>
        <span className={`${skeleton.bone} ${styles.boneQuestion}`} />
        <span className={`${skeleton.bone} ${styles.boneMeta}`} />
      </span>
      <span className={`${skeleton.bone} ${styles.boneTag}`} />
    </div>
  );
}
