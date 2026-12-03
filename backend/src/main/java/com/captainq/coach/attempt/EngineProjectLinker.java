package com.captainq.coach.attempt;

import com.captainq.coach.proposal.ProposalCleanup;
import com.captainq.coach.document.DocumentFile;
import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.EngineClient.ProjectSync;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessageService;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.ScriptService;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.stereotype.Component;

import java.util.Objects;
import java.util.Optional;

/**
 * 제안 ↔ 엔진 발표 건 연결 (회의 안건 6 A).
 * 엔진 발표 건 = 제안의 "정답지"(꼭 전달할 메시지·슬라이드·스크립트·제한 시간). 엔진은 이걸 보고 내용 누락·슬라이드 번호·시간 초과를 판정하고,
 * 같은 발표 건의 지난 회차와도 비교한다.
 * 분석을 시작할 때 부름 → 제안을 만들 때가 아니라서, 예전에 만든 제안도 첫 분석 때 저절로 연결됨.
 * 엔진 호출은 트랜잭션 밖, 번호 저장만 AttemptService의 트랜잭션에서 (AttemptAnalysisService와 같은 구조라 @Transactional 없음)
 */
@Slf4j
@Component
@RequiredArgsConstructor
public class EngineProjectLinker {

    private final ProposalRepository proposalRepository;
    private final AttemptService attemptService;
    private final EngineClient engineClient;
    private final DocumentService documentService; // 발표 자료 파일 꺼내기 (안건 6 ②)
    private final KeyMessageService keyMessageService; // 꼭 전달할 메시지
    private final ProposalCleanup cleanup;
    private final ScriptService scriptService; // 스크립트 화면에서 고친 스크립트

    // 제안의 엔진 발표 건 번호. 없으면 만들고, 있으면 제목·제한 시간을 제안과 맞춘 뒤, 발표 자료도 최신으로 맞춰서 돌려줌
    public String ensureProject(Long proposalId) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        String linkedId = proposal.getEngineProjectId();

        // 이미 연결된 발표 건을 그대로 쓰는지 (제목·제한 시간만 맞춤). 아니면 처음 분석이거나 엔진에서 사라져서 새로 만듦
        ProjectSync sync = linkedId == null ? ProjectSync.MISSING
                : engineClient.updateProject(linkedId, proposal.getTitle(), proposal.getPresentationMinutes());
        boolean reused = sync != ProjectSync.MISSING;
        String projectId = reused ? linkedId : createAndLink(proposalId, proposal, linkedId);

        // 자료를 최신으로 맞춤. 이미 보낸 버전 = 그대로 쓰는 발표 건이면 기록된 버전, 새로 만든 발표 건이면 아무것도 안 보낸 상태(null)
        syncSlides(proposalId, projectId, reused ? proposal.getEngineSlidesVersion() : null,
                sync == ProjectSync.NEEDS_SLIDE_REEXTRACTION);
        syncScript(proposalId, projectId); // 발표 자료 다음에: 자료를 올리면 엔진이 노트로 스크립트를 덮어서
        syncText(proposalId, projectId, DocumentType.RFP, reused ? proposal.getEngineRfpVersion() : null);
        syncText(proposalId, projectId, DocumentType.PROPOSAL_DOC, reused ? proposal.getEngineProposalDocVersion() : null);
        syncMessages(proposalId, projectId);
        return projectId;
    }

    /**
     * 꼭 전달할 메시지를 엔진 발표 건에 보냄 → 엔진이 발표에서 말했는지 판정 (리포트 "빠뜨린 메시지" 카드).
     * 버전 기록 없이 매번 보냄: 많아야 10줄이라 가볍고, 기록을 두면 메시지를 고칠 때마다 버전도 올려야 해서 놓치기 쉬움
     * 빈 목록이어도 보냄: 엔진에는 자동 추출이 저장해 둔 메시지나 예전 목록이 남아 있을 수 있음 → 우리 목록(빈 것)으로 덮어야
     * 사용자가 지운 메시지로 판정하지 않음
     * 보내기가 실패해도 분석은 계속 (syncSlides와 같음). 이번 리포트는 엔진에 남아 있던 메시지로 판정될 수 있음
     */
    private void syncMessages(Long proposalId, String engineProjectId) {
        try {
            engineClient.updateProjectMessages(engineProjectId, keyMessageService.findForEngine(proposalId));
        } catch (BusinessException e) {
            log.warn("메시지를 엔진에 보내지 못해 이번 분석은 엔진에 있던 메시지로 진행: proposalId={} reason={}",
                    proposalId, e.getErrorCode());
        }
    }

    /**
     * 스크립트 화면에서 고친 스크립트를 엔진 발표 건에 보냄. 엔진은 이걸로 장 넘김 시각·스크립트 대조·메시지 추천을 함.
     * 이게 없으면 엔진은 pptx 노트(발표 자료를 올릴 때 넣은 것)만 알아서, 화면에서 고친 내용이 분석·코치에 안 쓰임.
     * 메시지처럼 버전 기록 없이 매번 보냄: 장마다 글을 고칠 때마다 버전을 올리기 번거롭고, 글이라 가벼움.
     * 보낼 스크립트가 없으면(ScriptService.findForEngine 참고) 엔진 것을 그대로 둠.
     * 보내기가 실패해도 분석은 계속 (syncMessages와 같음). 이번 분석은 엔진에 있던 스크립트로 진행될 수 있음
     */
    private void syncScript(Long proposalId, String engineProjectId) {
        Optional<String> script = scriptService.findForEngine(proposalId);
        if (script.isEmpty()) {
            return;
        }
        try {
            engineClient.updateProjectScript(engineProjectId, script.get());
        } catch (BusinessException e) {
            log.warn("스크립트를 엔진에 보내지 못해 이번 분석은 엔진에 있던 스크립트로 진행: proposalId={} reason={}",
                    proposalId, e.getErrorCode());
        }
    }

    /**
     * 최신 발표 자료를 엔진 발표 건에 보냄 (안건 6 ②). 이미 보낸 버전이면 건너뜀.
     * 보내기가 실패해도 분석은 계속함: 발표 자료가 없어도 말하기 지표(속도·군말·시선)는 채점되고,
     * 버전을 남기지 않았으니 다음 분석 때 다시 보냄 (파일을 못 읽는 경우는 uploadSlidesOrClear)
     */
    private void syncSlides(Long proposalId, String engineProjectId, Integer sentSlidesVersion, boolean reextractRequired) {
        // 버전만 먼저 봄 (파일은 아직 안 읽음). 올린 적 없거나 이미 보낸 버전이면 할 일 없음
        // sentSlidesVersion은 null일 수 있어서 Objects.equals
        Optional<Integer> latestVersion = documentService.findLatestVersion(proposalId, DocumentType.SLIDES);
        if (latestVersion.isEmpty()) {
            clearRemovedSlides(proposalId, engineProjectId, sentSlidesVersion);
            return;
        }
        if (Objects.equals(latestVersion.get(), sentSlidesVersion) && !reextractRequired) {
            return;
        }

        // 꺼내기·보내기·기록을 한 try에: 파일이 사라졌거나(DB 줄만 남음, 재배포 등) 못 읽어도, 엔진에 못 보내도 분석은 계속
        // 기록은 보내기가 성공해야만 → 실패하면 다음 분석 때 다시 시도
        try {
            Optional<DocumentFile> latestFile = documentService.findLatestFile(proposalId, DocumentType.SLIDES);
            if (latestFile.isEmpty()) { // 버전을 본 뒤 그 사이 문서가 지워짐 (드묾)
                return;
            }
            try (DocumentFile file = latestFile.get()) { // 임시 파일은 다 보내면 지움
                if (Objects.equals(file.version(), sentSlidesVersion)) {
                    if (reextractRequired) {
                        // 읽을 수 없는 원본이면 엔진이 해당 슬라이드만 비우고 처리 완료를 기록한다.
                        // 일반 clearSlides는 사용자가 고친 대본까지 지우므로 여기서는 호출하지 않는다.
                        engineClient.reextractSlides(engineProjectId, file);
                    }
                    return;
                }
                uploadSlidesOrClear(proposalId, engineProjectId, file);
                attemptService.saveEngineSlidesVersion(proposalId, engineProjectId, sentSlidesVersion, file.version());
            }
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.DOCUMENT_PROCESSING_BUSY || e.getErrorCode() == ErrorCode.ENGINE_TIMEOUT) throw e;
            log.warn("발표 자료를 엔진에 보내지 못해 이번 분석은 자료 없이 진행: proposalId={} reason={}",
                    proposalId, e.getErrorCode());
        }
    }

    /**
     * 발표 자료를 지웠는데 엔진 발표 건에는 예전에 보낸 것이 남아 있으면(보낸 버전 기록이 있음) 비움 → 지운 자료로 분석하지 않게.
     * 비운 뒤 기록을 null로. 비우기가 실패하면 기록을 그대로 둬서 다음 분석 때 다시 시도 (분석은 계속)
     */
    private void clearRemovedSlides(Long proposalId, String engineProjectId, Integer sentSlidesVersion) {
        if (sentSlidesVersion == null) {
            return;
        }
        try {
            engineClient.clearSlides(engineProjectId);
            attemptService.saveEngineSlidesVersion(proposalId, engineProjectId, sentSlidesVersion, null);
        } catch (BusinessException e) {
            log.warn("지운 발표 자료를 엔진에서 비우지 못함 (다음 분석 때 다시): proposalId={} reason={}",
                    proposalId, e.getErrorCode());
        }
    }

    /**
     * 발표 자료를 올림. 엔진이 못 읽는 파일(망가진 파일·글꼴이 깨진 PDF, DOCUMENT_TEXT_UNREADABLE)이면 발표 건의 발표 자료를 비움
     * 왜 비우고 기록까지 하나 (extractTextOrEmpty와 같은 이유): 그냥 넘기면 엔진에 예전 버전 슬라이드·노트 대본이 남아
     * 새 리허설을 옛 자료로 분석하고, 기록이 없으니 분석할 때마다 같은 파일을 또 보내 또 거절당함.
     * 사용자가 파일을 다시 올리면 버전이 올라가서 그때 다시 시도함
     * 엔진 연결 실패(ENGINE_UNAVAILABLE)는 그대로 던짐 → syncSlides가 기록 없이 넘어가 다음 분석 때 다시 시도
     */
    private void uploadSlidesOrClear(Long proposalId, String engineProjectId, DocumentFile file) {
        try {
            engineClient.uploadSlides(engineProjectId, file);
        } catch (BusinessException e) {
            if (e.getErrorCode() != ErrorCode.DOCUMENT_TEXT_UNREADABLE) {
                throw e;
            }
            log.warn("발표 자료를 읽지 못해 발표 건의 발표 자료를 비움 (다시 올리기 전까지 다시 안 보냄): proposalId={}",
                    proposalId);
            engineClient.clearSlides(engineProjectId); // 비우기가 실패하면(ENGINE_UNAVAILABLE) 기록 없이 다음 분석 때 다시
        }
    }

    /**
     * 최신 RFP·제안서를 글로 바꿔 엔진 발표 건에 넣음 (rfp_text·proposal_text, #91). 이미 보낸 버전이면 건너뜀.
     * 엔진은 이 글로 "RFP와 숫자가 다르게 말한 곳"·발표 전략을 만듦. 없어도 리포트는 나옴 → 실패해도 분석은 계속 (syncSlides와 같음)
     */
    private void syncText(Long proposalId, String engineProjectId, DocumentType type, Integer sentVersion) {
        // 버전만 먼저 봄. 올린 적 없거나 이미 보낸 버전이면 할 일 없음
        Optional<Integer> latestVersion = documentService.findLatestVersion(proposalId, type);
        if (latestVersion.isEmpty()) {
            clearRemovedText(proposalId, engineProjectId, type, sentVersion);
            return;
        }
        if (Objects.equals(latestVersion.get(), sentVersion)) {
            return;
        }
        // 꺼내기·글 뽑기·넣기·기록을 한 try에: 어디서 실패해도 분석은 계속, 기록은 다 성공해야만
        try {
            Optional<DocumentFile> latestFile = documentService.findLatestFile(proposalId, type);
            if (latestFile.isEmpty()) {
                return;
            }
            try (DocumentFile file = latestFile.get()) { // 임시 파일은 글을 뽑으면 지움
                String text = extractTextOrEmpty(proposalId, type, file);
                engineClient.updateProjectText(engineProjectId, type, text);
                attemptService.saveEngineTextVersion(proposalId, engineProjectId, type, sentVersion, file.version());
            }
        } catch (BusinessException e) {
            if (e.getErrorCode() == ErrorCode.DOCUMENT_PROCESSING_BUSY || e.getErrorCode() == ErrorCode.ENGINE_TIMEOUT) throw e;
            log.warn("문서 글을 엔진에 보내지 못해 이번 분석은 그 글 없이 진행: proposalId={} type={} reason={}",
                    proposalId, type, e.getErrorCode());
        }
    }

    // RFP·제안서를 지웠는데 엔진 발표 건에 예전 글이 남아 있으면 빈 글로 덮음 (clearRemovedSlides와 같은 규칙)
    private void clearRemovedText(Long proposalId, String engineProjectId, DocumentType type, Integer sentVersion) {
        if (sentVersion == null) {
            return;
        }
        try {
            engineClient.updateProjectText(engineProjectId, type, "");
            attemptService.saveEngineTextVersion(proposalId, engineProjectId, type, sentVersion, null);
        } catch (BusinessException e) {
            log.warn("지운 문서 글을 엔진에서 비우지 못함 (다음 분석 때 다시): proposalId={} type={} reason={}",
                    proposalId, type, e.getErrorCode());
        }
    }

    /**
     * 파일에서 글을 뽑음. 사용자 파일 문제(스캔 PDF·깨진 파일, DOCUMENT_TEXT_UNREADABLE)면 빈 글 (#98 리뷰 1번)
     * 왜 빈 글로 넣고 기록까지 하나: 그냥 넘기면 엔진에 예전 버전 글이 남아 옛 RFP로 숫자 대조·질의응답을 하고,
     * 기록이 없으니 분석할 때마다 같은 파일을 또 보내 또 거절당함 → 빈 글로 덮어 옛 글을 지우고, 이 버전은 처리한 것으로 기록.
     * 사용자가 파일을 다시 올리면 버전이 올라가서 그때 다시 시도함
     * 엔진 연결 실패(ENGINE_UNAVAILABLE)는 다음엔 될 수 있으니 그대로 던짐 → syncText가 기록 없이 넘어가 다음 분석 때 다시 시도
     */
    private String extractTextOrEmpty(Long proposalId, DocumentType type, DocumentFile file) {
        try {
            return engineClient.extractText(file);
        } catch (BusinessException e) {
            if (e.getErrorCode() != ErrorCode.DOCUMENT_TEXT_UNREADABLE) {
                throw e;
            }
            log.warn("문서에서 글을 읽지 못해 빈 글로 넣음 (다시 올리기 전까지 다시 안 보냄): proposalId={} type={}",
                    proposalId, type);
            return "";
        }
    }

    // 엔진에 새로 만들고 제안에 저장한 뒤, 제안에 실제로 남은 번호를 돌려줌
    // staleId가 null이면 처음 연결(비어 있을 때만 저장), 아니면 사라진 번호를 새 번호로 바꿈
    // 남은 번호가 내가 만든 것과 다르면 다른 요청이 먼저 연결한 것 → 내가 만든 건 엔진에서 지움
    // 저장이 실패해도(그 사이 제안이 지워짐 = PROPOSAL_NOT_FOUND 등) 내가 만든 건 지우고 에러는 그대로 올림 → 엔진에 주인 없는 발표 건이 안 남음
    private String createAndLink(Long proposalId, Proposal proposal, String staleId) {
        String createdId = engineClient.createProject(proposal.getTitle(), proposal.getPresentationMinutes());
        String keptId;
        try {
            keptId = staleId == null
                    ? attemptService.saveEngineProjectId(proposalId, createdId)
                    : attemptService.replaceEngineProjectId(proposalId, staleId, createdId);
        } catch (RuntimeException e) {
            try {
                cleanup.engineProject(proposalId, createdId);
            } catch (RuntimeException cleanupFailure) {
                e.addSuppressed(cleanupFailure);
            }
            throw e;
        }
        if (!createdId.equals(keptId)) {
            cleanup.engineProject(proposalId, createdId);
        }
        return keptId;
    }
}
