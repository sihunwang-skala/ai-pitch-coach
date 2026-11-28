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
        // TODO(승민): QaQuestionService.updateQuestions와 같은 순서로. 명세 = KeyMessageServiceTest
        //  1) 제안을 잠그고 읽기 (proposalRepository.findByIdForUpdate) — 없으면 PROPOSAL_NOT_FOUND, 아무것도 지우지 않음
        //     왜 잠그나: 빠르게 두 번 저장하면 두 요청이 동시에 "지우고 넣기"를 해서 메시지가 두 벌 남을 수 있음
        //  2) 그 제안의 메시지를 모두 지우기 (deleteAllByProposalId)
        //  3) 보낸 순서대로 KeyMessage.of(제안, 순서 번호, 글, 출처, 근거)를 만들어 한 목록에 모으기
        //     - 글은 앞뒤 공백을 뺌 (strip)
        //     - 근거(why)도 앞뒤 공백을 빼고, 비었으면(null이거나 공백뿐) null로 — 화면이 "근거 없음"을 null 하나로만 보게
        //  4) saveAll로 한 번에 저장하고, 저장된 목록을 KeyMessageResponse로 바꿔 돌려주기
        Proposal proposal = proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        keyMessageRepository.deleteAllByProposalId(proposalId);

        List<KeyMessagesUpdateRequest.Item> items = request.messages();
        List<KeyMessage> messages = new ArrayList<>();
        for (int i = 0; i < items.size(); i++) {
            KeyMessagesUpdateRequest.Item item = items.get(i);
            String why = item.why() == null || item.why().isBlank() ? null : item.why().strip();
            messages.add(KeyMessage.of(proposal, i,
                    item.text().strip(),
                    item.source(),
                    why));
        }
        List<KeyMessage> saved = keyMessageRepository.saveAll(messages);
        return saved.stream()
                .map(KeyMessageResponse::from)
                .toList();
    }
}
