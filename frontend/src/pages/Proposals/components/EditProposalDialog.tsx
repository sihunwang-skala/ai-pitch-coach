// src/pages/Proposals/components/EditProposalDialog.tsx — 제안 정보 수정 창. 제안 상세를 받아 온 뒤 새 제안 만들기 창을 값이 채워진 채로 엶
import { useProposalQuery } from '@/queries/proposals';
import { NewProposalDialog } from './NewProposalDialog';

interface EditProposalDialogProps {
  proposalId: number;
  onClose: () => void;
}

export function EditProposalDialog({ proposalId, onClose }: EditProposalDialogProps) {
  const { data } = useProposalQuery(proposalId);

  // TODO: 받아 오는 중·실패했을 때 안내 (지금은 받아 올 때까지 창이 열리지 않음)
  if (data === undefined) return null;

  // 창이 열려 있는 동안 상세를 다시 받아도 입력하던 값은 그대로 둠 (처음 값으로만 채움)
  return <NewProposalDialog editing={data} onClose={onClose} />;
}
