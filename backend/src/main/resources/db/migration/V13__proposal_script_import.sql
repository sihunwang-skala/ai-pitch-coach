-- 발표 대본 올리기 기록 (자료 올리기의 '발표 대본 (선택)'). 대본 파일은 저장하지 않고 이름과 올린 때만 남김
-- - 자료 올리기에 다시 들어와도 다른 문서처럼 파일 이름·올린 때를 보여 주고, 제안 홈·내 제안 카드의 ② 발표 스크립트를 완료로 표시
-- - 다시 올리면 덮어씀. 지우기(DELETE …/script/import)를 하면 둘 다 NULL로 돌아감 (발표 자료가 바뀌어 스크립트를 다시 만들어도 남음)
-- - 기존 제안은 NULL(안 올림). V10~V12는 열린 PR #357 자리 → 그 PR이 먼저 머지된 뒤에 머지
ALTER TABLE proposal ADD COLUMN IF NOT EXISTS script_file_name varchar(255);
ALTER TABLE proposal ADD COLUMN IF NOT EXISTS script_imported_at timestamp(6);
