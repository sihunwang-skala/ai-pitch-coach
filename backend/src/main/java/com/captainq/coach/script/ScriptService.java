package com.captainq.coach.script;

import com.captainq.coach.document.DocumentRef;
import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.document.SlidePreview;
import com.captainq.coach.global.storage.ObjectStorage;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageRepository;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.dto.ScriptImportedFile;
import com.captainq.coach.script.dto.ScriptSlideResponse;
import com.captainq.coach.script.dto.ScriptSlideUpdateRequest;
import com.captainq.coach.script.dto.ScriptView;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.regex.Pattern;
import java.util.stream.Collectors;

// 발표 스크립트의 DB 일 (GET·PUT /api/proposals/{proposalId}/script). 발표 자료 파일을 읽는 일은 ScriptLoader가 트랜잭션 밖에서 함
@Service
@RequiredArgsConstructor
@Transactional(readOnly = true)
public class ScriptService {

    // 노트의 시간 표시 "[30초]" "[약 1분 쉬고]" — 엔진 messages.TIME_CUE와 같은 식
    private static final Pattern TIME_CUE = Pattern.compile("\\[\\s*(약\\s*)?\\d+(\\.\\d+)?\\s*(초|분)[^\\]]*\\]\\s*");

    private final ScriptSlideRepository scriptSlideRepository;
    private final ProposalRepository proposalRepository;
    private final KeyMessageRepository keyMessageRepository;
    private final ScriptAssembler scriptAssembler;
    private final DocumentService documentService;
    private final ObjectStorage objectStorage;

    // 스크립트 화면 전체. 스크립트 줄이 아직 없으면 slides가 빈 리스트. 없는 제안이면 404
    public ScriptView getScript(Long proposalId) {
        Proposal proposal = proposalRepository.findById(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        List<ScriptSlide> slides = scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(proposalId);
        List<KeyMessage> keyMessages = keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(proposalId);
        SlidePreview preview = documentService.findSlidePreview(proposalId).orElse(null);
        String slidesKey = preview == null ? null : preview.documentId() + "-v" + preview.version();
        return scriptAssembler.assemble(slides, keyMessages, proposal.getPresentationMinutes(),
                slide -> imageUrl(slide, preview), slidesKey, importedFile(proposal));
    }

    // 마지막으로 올린 발표 대본. 안 올렸거나 지웠으면 null
    private static ScriptImportedFile importedFile(Proposal proposal) {
        return proposal.isScriptImported()
                ? new ScriptImportedFile(proposal.getScriptFileName(), proposal.getScriptImportedAt())
                : null;
    }

    /**
     * 그 장의 그림 주소. 그림이 없으면 null (아직 안 만들었거나 만들지 못함).
     * 스크립트 줄이 지금 올려 둔 자료로 만든 것일 때만 줌 — 자료를 다시 올린 직후에는 줄이 옛 자료 것이라 장 번호가 안 맞을 수 있음.
     * 주소는 부를 때마다 새로 만들고 DB·로그에 남기지 않음 (서명된 주소는 출입증). 못 만들면 그 장만 그림 없이
     */
    private String imageUrl(ScriptSlide slide, SlidePreview preview) {
        if (preview == null || !preview.has(slide.getSlideNo()) || !slide.isFrom(preview.ref())) {
            return null;
        }
        try {
            return objectStorage.createDownloadUrl(preview.key(slide.getSlideNo()));
        } catch (BusinessException e) {
            return null;
        }
    }

    /**
     * 엔진 발표 건에 넣을 스크립트 글 (EngineProjectLinker가 분석 시작·AI 추천·코치·실시간 질의응답 직전에 보냄).
     * 모양은 엔진이 pptx 노트로 만드는 것과 같음: "[슬라이드 N]\n대사"를 빈 줄로 잇고, 노트의 "[30초]" 같은 시간 표시는 지움
     * (엔진 messages.notes_script의 TIME_CUE와 같은 식 — 안 지우면 엔진이 줄 앞 [30초]를 모르는 동작 태그로 읽음, #190 인서 님 3).
     * 지금 자료로 만든 스크립트가 없으면(findCurrentSlideTexts 참고) 보내지 않음 → 엔진에는 노트 스크립트가 그대로 남음.
     * 모든 장이 빈 글이면 빈 글("")을 보냄: 사용자가 다 지웠거나 노트가 없는 자료라 엔진 스크립트도 비어 있어야 맞음
     * (안 보내면 전에 보낸 글이 엔진에 남음, #190 인서 님 2). 노트가 있는 자료면 줄의 처음 글이 노트라 다 비는 일이 없음
     */
    public Optional<String> findForEngine(Long proposalId) {
        return findCurrentSlideTexts(proposalId).map(texts -> texts.values().stream().allMatch(String::isBlank)
                ? ""
                : texts.entrySet().stream()
                        .map(entry -> "[슬라이드 " + entry.getKey() + "]\n"
                                + TIME_CUE.matcher(entry.getValue()).replaceAll("").strip())
                        .collect(Collectors.joining("\n\n")));
    }

    /**
     * 지금 올려 둔 발표 자료로 만든 스크립트의 장 번호 → 글 (장 번호 순서). AI 코치 추천 문장을 확인할 때도 씀.
     * 빈 Optional인 경우:
     * - 발표 자료가 없음 (자료를 지우면 엔진 쪽 스크립트도 같이 비움)
     * - 스크립트 줄이 없음 (스크립트 화면을 한 번도 안 열었음)
     * - 줄이 지금 올려 둔 자료로 만든 것이 아님 (자료를 바꾼 뒤 화면을 아직 안 열어 옛 자료의 장 번호라 어긋남)
     */
    public Optional<Map<Integer, String>> findCurrentSlideTexts(Long proposalId) {
        Optional<DocumentRef> source = documentService.findLatestRef(proposalId, DocumentType.SLIDES);
        if (source.isEmpty()) {
            return Optional.empty();
        }
        List<ScriptSlide> slides = scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(proposalId);
        if (slides.isEmpty() || !slides.stream().allMatch(slide -> slide.isFrom(source.get()))) {
            return Optional.empty();
        }
        Map<Integer, String> texts = new LinkedHashMap<>();
        slides.forEach(slide -> texts.put(slide.getSlideNo(), slide.getText()));
        return Optional.of(texts);
    }

    /**
     * 지금 있는 스크립트 줄이 지금 올려 둔 발표 자료(source)로 만든 것인지 (ScriptLoader가 파일을 다시 읽을지 정할 때 봄).
     * 자료가 없으면(source == null) 줄도 없어야 맞음. 자료가 있으면 줄이 있고 그 자료로 만든 것이어야 맞음.
     * ※ 읽지 못한 자료(장이 0개)는 줄이 없어서 열 때마다 다시 읽어 봄 — 못 여는 파일은 올릴 때 막혀서 드묾
     */
    public boolean isUpToDate(Long proposalId, DocumentRef source) {
        List<ScriptSlide> slides = scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(proposalId);
        if (source == null) {
            return slides.isEmpty();
        }
        return !slides.isEmpty() && slides.stream().allMatch(slide -> slide.isFrom(source));
    }

    /**
     * 스크립트 줄을 그 발표 자료(source)에서 읽은 장들로 바꿈: 있던 줄은 모두 지우고(쓴 글도 사라짐) 새로 만듦.
     * 자료를 지운 경우는 source가 null이고 contents가 빈 리스트 → 지우기만 함.
     * 먼저 온 요청이 같은 자료로 이미 만들었으면 아무것도 안 함
     */
    @Transactional
    public void replaceSlides(Long proposalId, DocumentRef source, List<SlideContent> contents) {
        // 제안을 잠그고 읽음 — 화면을 동시에 두 번 열어 둘 다 "없네, 만들자"가 되면 스크립트가 두 벌 생김 → 한쪽씩 차례로
        Proposal proposal = proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        requireCurrentSource(proposalId, source);
        if (isUpToDate(proposalId, source) || (source != null && contents.isEmpty())) {
            return; // 읽기 실패나 동시 준비 요청이 기존 스크립트를 지우지 않게 함
        }
        scriptSlideRepository.deleteAllByProposalId(proposalId);
        scriptSlideRepository.flush(); // 지우기를 먼저 DB에 보냄 (새 줄 넣기와 순서가 섞이지 않게)
        // 대본 기록(파일 이름·올린 때)은 남김 — 지우는 것은 사용자가 ✕를 눌렀을 때만 (12/4 인서 님)
        if (source == null) {
            return;
        }
        List<ScriptSlide> slides = contents.stream()
                .map(content -> ScriptSlide.drafted(proposal, content, source))
                .toList();
        scriptSlideRepository.saveAll(slides);
    }

    // 그 장에 저장된 글 (AI로 고치기가 엔진에 보냄). 없는 장이면 404
    public String getSlideText(Long proposalId, int slideNo) {
        return scriptSlideRepository.findByProposalIdAndSlideNo(proposalId, slideNo)
                .map(ScriptSlide::getText)
                .orElseThrow(() -> new BusinessException(ErrorCode.SCRIPT_SLIDE_NOT_FOUND));
    }

    /**
     * AI가 고친 글을 넣었을 때의 그 장 (저장하지 않음). 화면은 이 장의 text만 입력 칸에 넣고, 저장은 사용자가 고르면 PUT으로.
     * 예상 시간·키워드 수는 고친 글로 다시 셈, aiDraft는 true(AI가 쓴 글). 그 사이 장이 사라졌으면 404
     */
    public ScriptSlideResponse previewRewritten(Long proposalId, int slideNo, String rewritten) {
        List<KeyMessage> keyMessages = keyMessageRepository.findAllByProposalIdOrderByOrderNoAsc(proposalId);
        ScriptSlideResponse slide = getScript(proposalId).slides().stream()
                .filter(found -> found.slideNo() == slideNo)
                .findFirst()
                .orElseThrow(() -> new BusinessException(ErrorCode.SCRIPT_SLIDE_NOT_FOUND));
        int keywordCount = (int) keyMessages.stream()
                .filter(message -> ScriptAssembler.includes(rewritten, message.getText()))
                .count();
        return new ScriptSlideResponse(slide.slideNo(), slide.title(), slide.sourceText(), slide.imageUrl(), rewritten, true,
                scriptAssembler.estimateSec(rewritten), slide.recommendedSec(), keywordCount);
    }

    /**
     * 발표 대본 올리기 (ScriptImporter): 장 번호 → 글을 그 장에 넣음 (있던 글은 덮음, 대본에 없는 장은 그대로).
     * 그 사이 발표 자료가 바뀌었으면 409를 돌려주고 현재 장의 대본을 보존함.
     * 한 장 이상 넣었을 때만 대본 파일 이름과 올린 때를 제안에 남김 (다시 올리면 덮어씀) — 자료 올리기·제안 홈·내 제안 카드가 봄.
     * 0장이면(예: 3장짜리 자료에 [9장]만 있는 대본) 이전 기록을 그대로 둠 (#370 지원 님)
     */
    @Transactional
    public int importTexts(Long proposalId, DocumentRef source, String fileName, Map<Integer, String> texts) {
        // 제안을 잠금 — 스크립트를 다시 만드는 일(replaceSlides)·대본 지우기(clearImport)와 차례로
        Proposal proposal = proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        requireCurrentSource(proposalId, source);
        List<ScriptSlide> slides = scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(proposalId);
        if (source == null || slides.isEmpty() || slides.stream().anyMatch(slide -> !slide.isFrom(source))) {
            throw new BusinessException(ErrorCode.SCRIPT_SLIDES_NOT_READY);
        }
        int filled = 0;
        for (ScriptSlide slide : slides) {
            String text = texts.get(slide.getSlideNo());
            if (text != null) {
                slide.edit(text);
                filled += 1;
            }
        }
        if (filled > 0) {
            proposal.recordScriptImport(fileName, LocalDateTime.now());
        }
        return filled;
    }

    /**
     * 발표 대본 지우기 (DELETE /api/proposals/{proposalId}/script/import): 대본 기록을 지우고 모든 장의 스크립트 글을 비움.
     * 되돌릴 수 없음 (화면이 먼저 물어봄). 대본을 올린 적이 없어도 똑같이 비움. 없는 제안이면 404
     */
    @Transactional
    public void clearImport(Long proposalId) {
        Proposal proposal = proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        proposal.clearScriptImport();
        scriptSlideRepository.findAllByProposalIdOrderBySlideNoAsc(proposalId).forEach(slide -> slide.edit(""));
    }

    private void requireCurrentSource(Long proposalId, DocumentRef source) {
        DocumentRef current = documentService.findLatestRef(proposalId, DocumentType.SLIDES).orElse(null);
        if (!Objects.equals(source, current)) {
            throw new BusinessException(ErrorCode.SCRIPT_SOURCE_CHANGED);
        }
    }

    // 한 장의 글을 바꾸고, 바뀐 화면 전체를 돌려줌. 없는 장이면 404. 5000자 초과는 요청 DTO 검사에서 이미 400
    @Transactional
    public ScriptView updateSlide(Long proposalId, int slideNo, ScriptSlideUpdateRequest request) {
        proposalRepository.findByIdForUpdate(proposalId)
                .orElseThrow(() -> new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));
        ScriptSlide slide = scriptSlideRepository.findByProposalIdAndSlideNo(proposalId, slideNo)
                .orElseThrow(() -> new BusinessException(ErrorCode.SCRIPT_SLIDE_NOT_FOUND));
        slide.edit(request.text()); // DB에서 꺼낸 객체라 값을 바꾸면 트랜잭션이 끝날 때 자동 저장됨
        return getScript(proposalId);
    }
}
