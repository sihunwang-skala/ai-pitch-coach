// src/queries/documents.ts — 문서 목록 조회·업로드 훅
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getDocuments, uploadDocument } from '@/api/document';
import { queryKeys } from '@/api/queryKeys';
import type { DocumentType } from '@/types/api';

interface UploadDocumentInput {
  type: DocumentType;
  file: File;
}

export function useDocumentsQuery(proposalId: number) {
  return useQuery({
    queryKey: queryKeys.documents(proposalId),
    queryFn: () => getDocuments(proposalId),
  });
}

// 올린 뒤 문서 목록과 내 제안 목록(마지막 작업 시각)을 다시 받음
export function useUploadDocumentMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ type, file }: UploadDocumentInput) => uploadDocument(proposalId, type, file),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.documents(proposalId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
    },
  });
}
