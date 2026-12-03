// pages/Rehearsal/ExternalAiChoice.tsx — 리허설별 외부 AI 처리 동의 안내와 선택란
import shared from './shared.module.css';
export const externalAiNotice =
  '실시간 리허설은 녹화를 시작한 순간부터, 저장된 영상은 분석 시작을 누른 뒤에 외부 처리를 시작해요. 받아쓰기·평가·질문 생성을 위해 음성, 발표 전사, RFP·제안서 내용이 OpenAI에 전송될 수 있어요. 외부 자료 검색을 사용하면 검색어도 해당 서비스에 전송돼요. 외부 서비스의 보관 기간은 이 화면에서 확인할 수 없어요.';

export function ExternalAiChoice({
  checked,
  disabled,
  onChange,
}: {
  checked: boolean;
  disabled?: boolean;
  onChange: (value: boolean) => void;
}) {
  return (
    <div className={shared.consent}>
      <label>
        <input
          type="checkbox"
          checked={checked}
          disabled={disabled}
          onChange={(e) => onChange(e.target.checked)}
        />
        이번 리허설에 외부 AI 분석 허용
      </label>
      <p className={shared.text}>
        {externalAiNotice} 선택하지 않으면 영상과 기기에서 감지한 지표만 프로젝트에 저장해요.
      </p>
    </div>
  );
}
