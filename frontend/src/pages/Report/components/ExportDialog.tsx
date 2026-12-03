// pages/Report/components/ExportDialog.tsx — 리포트 내보내기 창 (피그마 v3 '리포트 내보내기 창')
// 파일 형식: PDF(브라우저 인쇄 창 → PDF로 저장) · 이미지 PNG(html-to-image) · 글자만 복사(클립보드)
// 넣을 내용: 발표 리포트 · 질의응답 리포트 · 회차 비교 · 발표 영상의 문제 구간 장면
// 질의응답 리포트만 고르면 분석이 끝난 발표 회차가 없어도 내보낼 수 있음 (수정사항 #32)
// PDF·그림은 화면 밖에 내보낼 문서(ExportDocument)를 따로 그린 뒤 그것만 인쇄하거나 그림으로 바꿈 → 어느 탭에서 열어도 같은 결과
import { useEffect, useId, useRef, useState } from 'react';
import { toPng } from 'html-to-image';
import { Toast } from '@/components';
import { useToast } from '@/hooks/useToast';
import { useCompareQuery } from '@/queries/compare';
import { useProposalQuery } from '@/queries/proposals';
import { useReportQuery } from '@/queries/report';
import type { AttemptSummary } from '@/types/api';
import { formatMonthDay } from '@/utils/date';
import {
  exportFileName,
  exportText,
  needsAttempt,
  qaPracticeLabel,
  type ExportContents,
  type ExportFormat,
  type QaExport,
} from '../exportRules';
import { ExportDocument } from './ExportDocument';
import styles from './ExportDialog.module.css';

const MIN_COMPARE_ATTEMPTS = 2; // 회차 비교는 분석이 끝난 회차가 2개부터 (RehearsalLayout과 같은 기준)

const COMPARE_FAILED = '회차 비교를 받지 못했어요. 다시 누르거나 회차 비교를 빼고 내보내 주세요';

const FORMATS: { value: ExportFormat; label: string; note: string }[] = [
  { value: 'pdf', label: 'PDF', note: '보고용 문서' },
  { value: 'png', label: '이미지 (PNG)', note: '메신저 공유용' },
  { value: 'text', label: '글자만 복사', note: '메일 본문용' },
];

interface ExportDialogProps {
  proposalId: number;
  fromCompare: boolean; // 회차 비교 탭에서 열었으면 '회차 비교'를 골라 둔 채로 엶 (인서 님 #173 4)
  fromQa: boolean; // 질의응답 리포트 탭에서 열었으면 '질의응답 리포트'를 골라 둔 채로 엶
  attemptId: number | null; // 내보낼 발표 리포트의 회차 (보고 있는 회차 → 없으면 최근에 끝난 회차). 끝난 회차가 없으면 null
  doneAttempts: AttemptSummary[]; // 분석이 끝난 회차 (회차 비교 범위 글자에 씀)
  qa: QaExport | null; // 내보낼 질의응답 연습 (끝난 연습이 없거나 채점 중이면 null)
  onClose: () => void;
}

export function ExportDialog({
  proposalId,
  fromCompare,
  fromQa,
  attemptId,
  doneAttempts,
  qa,
  onClose,
}: ExportDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [format, setFormat] = useState<ExportFormat>('pdf');
  const hasAttempt = attemptId !== null;
  const canCompare = hasAttempt && doneAttempts.length >= MIN_COMPARE_ATTEMPTS;
  const canQa = qa !== null;
  // 처음 골라 둘 것: 연 탭의 리포트 (질의응답 탭 → 질의응답, 회차 비교 탭 → 회차 비교, 그 밖 → 발표 리포트)
  const [contents, setContents] = useState<ExportContents>(() => {
    const none = { report: false, qa: false, compare: false, scenes: false };
    if (fromQa && canQa) return { ...none, qa: true };
    if (fromCompare && canCompare) return { ...none, compare: true };
    if (hasAttempt) return { ...none, report: true };
    return { ...none, qa: canQa };
  });
  // 내보내는 중인 형식 (PDF·그림은 문서를 다 그릴 때까지 기다림). null이면 고르는 중
  const [running, setRunning] = useState<'pdf' | 'png' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { toast, showToast } = useToast();

  const report = useReportQuery(proposalId, attemptId);
  const compare = useCompareQuery(proposalId, { enabled: canCompare && contents.compare });
  const proposal = useProposalQuery(proposalId); // 질의응답 리포트만 내보낼 때 머리·파일 이름에 쓸 제안 이름

  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  // PDF·그림을 만드는 중에 회차 비교를 못 받으면 비교 없이 만들지 않고 멈춤 (인서 님 #173 3)
  // 다시 누르면 다시 받고(isFetching), 받는 동안 문서는 기다림
  const wantsCompare = canCompare && contents.compare;
  const compareFailed = wantsCompare && compare.isError;
  const blocked = running !== null && compareFailed && !compare.isFetching;

  const attempt = doneAttempts.find((item) => item.attemptId === attemptId);
  const sorted = [...doneAttempts].sort((a, b) => a.attemptNo - b.attemptNo);
  const reportNote =
    attempt === undefined
      ? ''
      : [
          `${attempt.attemptNo}회차`,
          attempt.rehearsedAt === null ? null : formatMonthDay(attempt.rehearsedAt),
        ]
          .filter((part) => part !== null)
          .join(' · ');
  const compareNote = canCompare
    ? `${sorted[0].attemptNo}–${sorted[sorted.length - 1].attemptNo}회차`
    : '2회차부터';
  // 고른 것만 봄 — 꺼진 칸(회차·연습이 없음)이 켜진 채로 남아 있어도 넣지 않음
  const chosen: ExportContents = {
    report: hasAttempt && contents.report,
    qa: canQa && contents.qa,
    compare: wantsCompare,
    scenes: hasAttempt && contents.scenes,
  };
  const nothingChosen = !chosen.report && !chosen.qa && !chosen.compare && !chosen.scenes;
  // 발표 리포트(회차)가 있어야 하는 것을 골랐으면 리포트를 받을 때까지 기다림. 질의응답만이면 안 기다림
  const reportData = report.data ?? null;
  // 질의응답만이면 머리·파일 이름에 제안 이름을 쓰니 제안을 받을 때까지 기다림 (받기 전에 그리면 다른 이름이 찍힘)
  // 발표 리포트를 넣으면 종합 평가의 '전략별' 칸에 제안 전략이 필요해서 제안도 기다림 (받기 전에 쓰면 "안 골랐어요"로 나옴)
  const waitingReport = needsAttempt(chosen)
    ? reportData === null || (chosen.report && proposal.isPending)
    : proposal.isPending;
  // 제안을 못 받았으면(오류) undefined → 글자 복사에서 전략별 칸을 뺌
  const strategy =
    proposal.data === undefined ? undefined : (proposal.data.presentationStrategy ?? null);
  const proposalTitle = proposal.data?.title ?? reportData?.header.proposalTitle ?? '';

  // 고른 것을 바꾸면 멈춰 있던 내보내기를 취소함 (회차 비교를 빼자마자 저절로 내보내지지 않게)
  function toggle(key: keyof ExportContents) {
    setRunning(null);
    setContents((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  async function handleExport() {
    setError(null);
    if (waitingReport || nothingChosen) return;
    if (format === 'text') {
      // refetch는 실패해도 던지지 않아서 결과를 직접 봄 — 비교 없이 "복사했어요"가 뜨지 않게 (인서 님 #173 3)
      const compareResult = wantsCompare ? await compare.refetch() : null;
      if (compareResult !== null && compareResult.data === undefined) {
        setError(COMPARE_FAILED);
        return;
      }
      try {
        await navigator.clipboard.writeText(
          exportText(reportData, chosen, compareResult?.data ?? null, qa, proposalTitle, strategy),
        );
        showToast('리포트를 글자로 복사했어요');
      } catch {
        setError('복사하지 못했어요. 다시 눌러 주세요');
      }
      return;
    }
    if (compareFailed) void compare.refetch(); // 지난번에 못 받았으면 다시 받고, 받는 동안 문서는 기다림
    setRunning(format); // 문서를 다 그리면 handleReady가 이어서 함
  }

  // 내보낼 문서를 다 그림 (데이터·장면 그림·글꼴까지) → 인쇄하거나 그림으로 바꿈
  async function handleReady(node: HTMLElement) {
    if (waitingReport) return;
    const fileName = exportFileName(reportData, chosen, qa, proposalTitle);
    if (running === 'pdf') {
      printAsPdf(fileName, onClose);
      return;
    }
    try {
      inlineSvgPaint(node);
      const dataUrl = await toPng(node, {
        pixelRatio: 2,
        backgroundColor: getComputedStyle(document.documentElement)
          .getPropertyValue('--color-surface')
          .trim(),
      });
      // 그리는 사이에 창을 닫았으면(닫기·취소·Esc) 문서가 화면에서 빠져 모양이 어긋난 그림이라 내려받지 않음 (#176 인서 님)
      // 만드는 동안 닫기를 막지는 않음 — 오래 걸릴 때 빠져나갈 길은 남겨 둠
      if (!node.isConnected) return;
      const link = document.createElement('a');
      link.href = dataUrl;
      link.download = `${fileName}.png`;
      link.click();
      setRunning(null);
      showToast('그림으로 저장했어요');
    } catch {
      setRunning(null);
      setError('그림을 만들지 못했어요. PDF로 내보내 보세요');
    }
  }

  const busy = running !== null && !blocked;
  const shownError = blocked ? COMPARE_FAILED : error;

  return (
    <dialog
      ref={dialogRef}
      className={styles.dialog}
      aria-labelledby={titleId}
      aria-busy={busy}
      onClose={onClose}
    >
      <header className={styles.header}>
        <h2 id={titleId} className={styles.title}>
          리포트 내보내기
        </h2>
        <button type="button" className={styles.close} onClick={onClose}>
          닫기
        </button>
      </header>

      {/* 만드는 동안은 형식·내용을 못 바꾸게 — 그리는 중에 문서가 빠지면 모양이 빠진 그림이 저장됨 (#173 인서 님) */}
      <fieldset className={styles.group} disabled={busy}>
        <legend className={styles.legend}>파일 형식</legend>
        <div className={styles.formats}>
          {FORMATS.map((item) => (
            <label
              key={item.value}
              className={`${styles.format} ${format === item.value ? styles.formatOn : ''}`}
            >
              <input
                type="radio"
                name="export-format"
                className={styles.srOnly}
                value={item.value}
                checked={format === item.value}
                onChange={() => {
                  setRunning(null);
                  setFormat(item.value);
                }}
              />
              <span className={styles.formatLabel}>{item.label}</span>
              <span className={styles.formatNote}>{item.note}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset className={styles.group} disabled={busy}>
        <legend className={styles.legend}>넣을 내용</legend>
        <div className={styles.checks}>
          <Check
            label="발표 리포트"
            note={hasAttempt ? reportNote : '분석이 끝난 회차가 없어요'}
            checked={chosen.report}
            disabled={!hasAttempt}
            onChange={() => toggle('report')}
          />
          <Check
            label="질의응답 리포트"
            note={qa === null ? '끝난 연습이 없어요' : qaPracticeLabel(qa)}
            checked={chosen.qa}
            disabled={!canQa}
            onChange={() => toggle('qa')}
          />
          <Check
            label="회차 비교"
            note={compareNote}
            checked={canCompare && contents.compare}
            disabled={!canCompare}
            onChange={() => toggle('compare')}
          />
          <Check
            label="발표 영상의 문제 구간 장면"
            note={format === 'text' ? '글자로는 시각과 내용만' : null}
            checked={chosen.scenes}
            disabled={!hasAttempt}
            onChange={() => toggle('scenes')}
          />
        </div>
      </fieldset>

      {shownError !== null && (
        <p className={styles.error} role="alert">
          {shownError}
        </p>
      )}
      {needsAttempt(chosen) && report.isError && (
        <p className={styles.error} role="alert">
          {report.error.message}
        </p>
      )}

      <footer className={styles.footer}>
        <button type="button" className={styles.cancel} onClick={onClose}>
          취소
        </button>
        <button
          type="button"
          className={styles.submit}
          disabled={busy || nothingChosen || waitingReport}
          onClick={() => void handleExport()}
        >
          {busy ? '만드는 중…' : '내보내기'}
        </button>
      </footer>

      {/* 내보낼 문서: 화면 밖에 그림 (PDF는 인쇄할 때만 보이고, 그림은 이것을 그대로 찍음) */}
      {running !== null && !blocked && !waitingReport && (
        <ExportDocument
          proposalId={proposalId}
          report={reportData}
          qa={chosen.qa ? qa : null}
          proposalTitle={proposalTitle}
          videoSource={attempt?.videoSource ?? null}
          contents={chosen}
          compare={compare.data ?? null}
          compareLoading={wantsCompare && (compare.isPending || compare.isFetching)}
          onReady={(node) => void handleReady(node)}
        />
      )}
      {toast !== null && <Toast message={toast} />}
    </dialog>
  );
}

// PDF: 브라우저 인쇄 창을 엶 (컴포넌트 밖 함수 — 문서 제목·body 표시를 바꾸는 일이라 화면 그리기와 떼어 둠)
// 되돌리기는 인쇄 창이 닫힌 뒤(afterprint)에 — print()에서 멈추지 않는 브라우저도 있어서 바로 다음 줄에서 되돌리면
// 표시가 먼저 지워져 앱 화면 전체가 인쇄될 수 있음 (인서 님 #173 2)
function printAsPdf(fileName: string, onDone: () => void) {
  const savedTitle = document.title;
  document.title = fileName; // 브라우저가 이 제목을 PDF 파일 이름으로 씀
  document.body.dataset.exporting = 'pdf'; // 인쇄할 때 앱(이 창 포함)은 숨기고 내보낼 문서만 (ExportDocument.module.css)
  window.addEventListener(
    'afterprint',
    () => {
      delete document.body.dataset.exporting;
      document.title = savedTitle;
      onDone();
    },
    { once: true },
  );
  window.print();
}

// 그림(PNG)으로 찍기 전에: SVG 안 도형의 색(CSS 클래스로 준 fill·stroke·stop-color)을 속성으로 옮겨 적음
// html-to-image가 SVG 도형에는 CSS 클래스 색을 옮기지 못해서, 그대로 찍으면 도넛·꺾은선 면이 검게 나옴
const SVG_PAINT = ['fill', 'stroke', 'stroke-width', 'stop-color', 'stop-opacity', 'opacity'];

function inlineSvgPaint(root: HTMLElement) {
  root.querySelectorAll('svg *').forEach((element) => {
    const computed = getComputedStyle(element);
    SVG_PAINT.forEach((name) => {
      const value = computed.getPropertyValue(name);
      if (value !== '') element.setAttribute(name, value);
    });
  });
}

function Check({
  label,
  note,
  checked,
  disabled = false,
  onChange,
}: {
  label: string;
  note: string | null;
  checked: boolean;
  disabled?: boolean;
  onChange?: () => void;
}) {
  return (
    <label className={`${styles.check} ${disabled ? styles.checkOff : ''}`}>
      <input
        type="checkbox"
        className={styles.box}
        checked={checked}
        disabled={disabled}
        onChange={onChange}
      />
      <span className={styles.checkLabel}>{label}</span>
      {note !== null && note !== '' && <span className={styles.checkNote}>{note}</span>}
    </label>
  );
}
