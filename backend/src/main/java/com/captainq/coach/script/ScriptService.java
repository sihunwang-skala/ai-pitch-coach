package com.captainq.coach.script;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageRepository;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.dto.ScriptSlideUpdateRequest;
import com.captainq.coach.script.dto.ScriptView;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;

// 발표 스크립트의 DB 일 (GET·PUT /api/proposals/{proposalId}/script). 발표 자료 파일을 읽는 일은 ScriptLoader가 트랜잭션 밖에서 함
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class ScriptService {

    private final ScriptSlideRepository scriptSlideRepository;
    private final ProposalRepository proposalRepository;
    private final KeyMessageRepository keyMessageRepository;
    private final ScriptAssembler scriptAssembler;

    // 스크립트 화면 전체. 스크립트 줄이 아직 없으면 slides가 빈 리스트. 없는 제안이면 404
    public ScriptView getScript(Long proposalId) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        List<ScriptSlide> slides = scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(proposalId);
        List<KeyMessage> keyMessages = keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(proposalId);
        return scriptAssembler.assemble(slides, keyMessages, proposal.getPresentationMinutes());
    }

    // 스크립트 줄을 이미 만들었는지 (ScriptLoader가 발표 자료를 읽을지 정할 때 봄)
    public boolean hasSlides(Long proposalId) {
        return scriptSlideRepository.existsByProposalId(proposalId);
    }

    // 발표 자료에서 읽은 장들로 스크립트 줄을 처음 만듦. 이미 있으면 아무것도 안 함
    @Transactional
    public void createSlides(Long proposalId, List<SlideContent> contents) {
        // 제안을 잠그고 읽음 — 화면을 동시에 두 번 열어 둘 다 "없네, 만들자"가 되면 스크립트가 두 벌 생김 → 한쪽씩 차례로
        Proposal proposal = proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        if (scriptSlideRepository.existsByProposalId(proposalId)) {
            return; // 먼저 온 요청이 이미 만듦
        }
        List<ScriptSlide> slides = contents.stream()
                .map(content -> ScriptSlide.drafted(proposal, content))
                .toList();
        scriptSlideRepository.saveAll(slides);
    }

    // 한 장의 글을 바꾸고, 바뀐 화면 전체를 돌려줌. 없는 장이면 404. 5000자 초과는 요청 DTO 검사에서 이미 400
    @Transactional
    public ScriptView updateSlide(Long proposalId, int slideNo, ScriptSlideUpdateRequest request) {
        ScriptSlide slide = scriptSlideRepository.findByProposalIdAndSlideNo(proposalId, slideNo)
                .orElseThrow(() -> new BusinessException(ErrorCode.SCRIPT_SLIDE_NOT_FOUND));
        slide.edit(request.text()); // DB에서 꺼낸 객체라 값을 바꾸면 트랜잭션이 끝날 때 자동 저장됨
        return getScript(proposalId);
    }
}
