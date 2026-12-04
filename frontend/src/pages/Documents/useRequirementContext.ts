// pages/Documents/useRequirementContext.ts — 필수 자료를 정하는 값(제안 전략 · 발표 대본이 있는지)을 받아 옴 (12/3 인서 님)
// 규칙은 documentRows.ts requiredDocuments. 전략이 대본을 필수로 하지 않으면 스크립트는 받지 않음
import { useQuery } from '@tanstack/react-query';
import { queryKeys } from '@/api/queryKeys';
import { syncScript } from '@/api/script';
import { useProposalQuery } from '@/queries/proposals';
import type { RequirementContext } from './documentRows';

export function useRequirementContext(proposalId: number): {
  context: RequirementContext;
  isPending: boolean;
} {
  const proposal = useProposalQuery(proposalId);
  const strategy = proposal.data?.presentationStrategy ?? null;
  const needsScript = strategy === 'PERSUASIVE' || strategy === 'ENGAGEMENT';
  // 스크립트 화면과 같은 캐시를 씀 (그림 기다리기용 다시 받기는 스크립트 화면만)
  const script = useQuery({
    queryKey: queryKeys.script(proposalId),
    queryFn: () => syncScript(proposalId),
    enabled: needsScript,
  });
  // 스크립트를 못 받았으면 막지 않음 (원래 화면이 스스로 오류를 보여 줌)
  const hasScript =
    !needsScript ||
    script.isError ||
    (script.data?.slides.some((slide) => slide.text.trim() !== '') ?? false);
  return {
    context: { strategy, hasScript },
    isPending: proposal.isPending || (needsScript && script.isPending),
  };
}
