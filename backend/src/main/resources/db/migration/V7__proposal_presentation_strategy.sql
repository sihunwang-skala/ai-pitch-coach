-- 제안 전략(발표 종류) 칸 (#304, 12/3 멘토링 뒤 결정). 새 제안 만들기·제안 정보 수정 창의 드롭다운 값
-- V6(#289)부터 ddl-auto: validate라 Hibernate가 칸을 만들어 주지 않음 → 여기서 칸과 허용 값 CHECK를 만든다
-- - 이미 칸이 있는 DB(V6 전에 ddl-auto: update로 이 엔티티를 띄운 로컬 DB)도 그대로: 칸은 IF NOT EXISTS, 제약은 지우고 다시
-- - 기존 제안은 NULL(안 고름). NULL은 CHECK를 통과함
-- 값을 더하면 V1처럼 이 제약을 바꾸는 마이그레이션을 새로 추가 (proposal/PresentationStrategy.java)
ALTER TABLE proposal ADD COLUMN IF NOT EXISTS presentation_strategy varchar(30);
ALTER TABLE proposal DROP CONSTRAINT IF EXISTS proposal_presentation_strategy_check;
ALTER TABLE proposal ADD CONSTRAINT proposal_presentation_strategy_check
    CHECK (presentation_strategy IN ('PERSUASIVE', 'ENGAGEMENT', 'CORPORATE'));
