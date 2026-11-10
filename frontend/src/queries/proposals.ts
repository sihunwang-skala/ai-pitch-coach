// src/queries/proposals.ts — 내 제안 목록 조회 훅

import { useQuery } from "@tanstack/react-query";
import { getProposals } from "@/api/proposals";
import { queryKeys } from "@/api/queryKeys";

export function useProposalsQuery() {
    return useQuery({
        queryKey: queryKeys.proposals(),
        queryFn: getProposals
    })
}