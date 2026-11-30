package com.captainq.coach.keymessage;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.dto.KeyMessageResponse;
import com.captainq.coach.keymessage.dto.KeyMessagesUpdateRequest;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.ArrayList;
import java.util.List;

// 꼭 전달할 메시지 (GET·PUT /api/proposals/{proposalId}/key-messages). 자동 추출은 KeyMessageSuggester (엔진 호출이라 트랜잭션 밖)
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class KeyMessageService {

    private final KeyMessageRepository keyMessageRepository;
    private final ProposalRepository proposalRepository;

    public List<KeyMessageResponse> getMessages(Long proposalId) {
        if (!proposalRepository.existsById(proposalId)) {
            throw new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        }
        return keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(proposalId).stream()
                .map(KeyMessageResponse::from)
                .toList();
    }

    // 엔진에 보낼 목록 (EngineProjectLinker가 분석 시작 때 부름). 제안이 있는지는 부르는 쪽이 이미 확인함
    public List<KeyMessage> findForEngine(Long proposalId) {
        return keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(proposalId);
    }

    // 목록 전체를 보낸 목록으로 바꾸고, 바뀐 목록을 돌려줌. 빈 글·300자 초과·10개 초과·출처 없음은 요청 DTO 검사에서 이미 400
    @Transactional
    public List<KeyMessageResponse> updateMessages(Long proposalId, KeyMessagesUpdateRequest request) {
        // 제안을 잠그고 읽음 — 빠르게 두 번 저장해서 두 요청이 동시에 "지우고 넣기"를 하면 메시지가 두 벌 남을 수 있음 → 한쪽씩 차례로
        Proposal proposal = proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        keyMessageRepository.deleteAllByProposalId(proposalId);

        // 보낸 순서대로 새 메시지를 만들어 한 목록에 모은 뒤 한 번에 저장 (순서 번호가 필요해서 인덱스 for)
        List<KeyMessagesUpdateRequest.Item> items = request.messages();
        List<KeyMessage> messages = new ArrayList<>();
        for (int i = 0; i < items.size(); i++) {
            KeyMessagesUpdateRequest.Item item = items.get(i);
            // 근거가 없거나 공백뿐이면 null — 화면이 "근거 없음"을 null 하나로만 보게
            String why = item.why() == null || item.why().isBlank() ? null : item.why().strip();
            messages.add(KeyMessage.added(proposal, i, item.text().strip(), item.source(), why, item.slide()));
        }
        List<KeyMessage> saved = keyMessageRepository.saveAll(messages); // 저장된 목록 (DB가 id를 채워 줌)
        return saved.stream()
                .map(KeyMessageResponse::from)
                .toList();
    }
}
