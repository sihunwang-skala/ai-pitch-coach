// src/queries/documents.ts — 문서 목록 조회·업로드·지우기 훅
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { deleteDocument, getDocuments, uploadDocument } from '@/api/document';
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

// 올린 뒤 문서 목록과 내 제안 목록(마지막 작업 시각)을 다시 받음.
// 발표 스크립트도 다시 받음 — 발표 자료가 바뀌면 서버가 스크립트를 새로 만들어서, 받아 둔 옛 스크립트를 보여 주면 안 됨
export function useUploadDocumentMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ type, file }: UploadDocumentInput) => uploadDocument(proposalId, type, file),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.documents(proposalId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
      queryClient.invalidateQueries({ queryKey: queryKeys.script(proposalId) });
    },
  });
}

// 지운 뒤에도 문서 목록과 내 제안 목록을 다시 받음 (올리기와 같음)
export function useDeleteDocumentMutation(proposalId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: number) => deleteDocument(proposalId, documentId),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: queryKeys.documents(proposalId) });
      queryClient.invalidateQueries({ queryKey: queryKeys.proposals() });
      queryClient.invalidateQueries({ queryKey: queryKeys.script(proposalId) });
    },
  });
}
