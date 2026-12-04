// pages/Rehearsal/ExternalAiChoice.tsx — 리허설별 외부 AI 처리 동의 안내와 선택란
import { useId } from 'react';
import styles from './ExternalAiChoice.module.css';
export const externalAiNotice =
  '실시간 리허설은 녹화를 시작한 순간부터, 저장된 영상은 분석 시작을 누른 뒤에 외부 처리를 시작해요. 받아쓰기·평가·질문 생성을 위해 음성, 발표 전사, RFP·제안서 내용이 OpenAI에 전송될 수 있어요. 외부 자료 검색을 사용하면 검색어도 해당 서비스에 전송돼요. 외부 서비스의 보관 기간은 이 화면에서 확인할 수 없어요.';

// 흰 카드 한 장: 제목 줄(누르면 켜고 끔) + 오른쪽 스위치, 아래 안내 (12/4 QA 11번 — 두 화면 모두 같은 모양)
export function ExternalAiChoice({
  checked,
  disabled,
  onChange,
}: {
  checked: boolean;
  disabled?: boolean;
  onChange: (value: boolean) => void;
}) {
  const id = useId();
  return (
    <section className={styles.card}>
      <label className={styles.head} htmlFor={id}>
        <span className={styles.title}>이번 리허설에 외부 AI 분석 허용</span>
        <input
          id={id}
          type="checkbox"
          role="switch"
          className={styles.switch}
          checked={checked}
          disabled={disabled}
          aria-describedby={`${id}-notice`}
          onChange={(e) => onChange(e.target.checked)}
        />
      </label>
      <p id={`${id}-notice`} className={styles.notice}>
        {externalAiNotice} 선택하지 않으면 영상과 기기에서 감지한 지표만 프로젝트에 저장해요.
      </p>
    </section>
  );
}
