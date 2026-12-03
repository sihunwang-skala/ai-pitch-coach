package com.captainq.coach.attempt;

import com.captainq.coach.document.DocumentFile;
import com.captainq.coach.document.DocumentService;
import com.captainq.coach.document.DocumentType;
import com.captainq.coach.engine.EngineClient;
import com.captainq.coach.engine.EngineClient.ProjectSync;
import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.keymessage.KeyMessageService;
import com.captainq.coach.keymessage.KeyMessageSource;
import com.captainq.coach.proposal.Proposal;
import com.captainq.coach.proposal.ProposalRepository;
import com.captainq.coach.script.ScriptService;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.EnumSource;
import org.mockito.InOrder;

import java.nio.file.Path;
import java.util.List;
import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.inOrder;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

// 제안 ↔ 엔진 발표 건 연결 규칙
class EngineProjectLinkerTest {

    private final ProposalRepository proposalRepository = mock(ProposalRepository.class);
    private final AttemptService attemptService = mock(AttemptService.class);
    private final EngineClient engineClient = mock(EngineClient.class);
    private final DocumentService documentService = mock(DocumentService.class); // 기본: 발표 자료 없음(빈 Optional)
    private final KeyMessageService keyMessageService = mock(KeyMessageService.class); // 기본: 메시지 없음(빈 목록)
    private final ScriptService scriptService = mock(ScriptService.class); // 기본: 보낼 스크립트 없음(빈 Optional)
    private final com.captainq.coach.proposal.ProposalCleanup cleanup = mock(com.captainq.coach.proposal.ProposalCleanup.class);
    private final EngineProjectLinker linker = new EngineProjectLinker(
            proposalRepository, attemptService, engineClient, documentService, keyMessageService, cleanup, scriptService);

    private final Proposal proposal = mock(Proposal.class);

    @BeforeEach
    void setUp() {
        when(proposalRepository.findById(7L)).thenReturn(Optional.of(proposal));
        when(proposal.getTitle()).thenReturn("신사업 제안");
        when(proposal.getPresentationMinutes()).thenReturn(15);
        // 엔진에 보낸 버전 기본값: 안 보냄(null). mock은 Integer에 0을 돌려줘서 직접 null로 (0은 "지운 문서가 엔진에 남음" 표시)
        when(proposal.getEngineSlidesVersion()).thenReturn(null);
        when(proposal.getEngineRfpVersion()).thenReturn(null);
        when(proposal.getEngineProposalDocVersion()).thenReturn(null);
    }

    @Test
    void 처음이면_엔진_발표_건을_만들어_연결함() {
        when(proposal.getEngineProjectId()).thenReturn(null);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p1");
        when(attemptService.saveEngineProjectId(7L, "p1")).thenReturn("p1");

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(cleanup, never()).engineProject(any(), anyString());
    }

    @Test
    void 이미_연결돼_있으면_제목과_제한_시간만_맞춤() { // 제안 정보를 고쳤어도 다음 분석 때 엔진에 반영됨
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient, never()).createProject(anyString(), org.mockito.ArgumentMatchers.any());
    }

    @Test
    void 엔진에서_발표_건이_사라졌으면_새로_만들어_바꿔_연결함() { // 엔진 데이터 초기화 등
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.MISSING);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p2");
        when(attemptService.replaceEngineProjectId(7L, "p1", "p2")).thenReturn("p2");

        assertThat(linker.ensureProject(7L)).isEqualTo("p2");
    }

    @Test
    void 동시에_다른_요청이_먼저_연결했으면_내가_만든_발표_건은_지움() { // 분석 시작이 두 번 겹친 경우
        when(proposal.getEngineProjectId()).thenReturn(null);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p9");
        when(attemptService.saveEngineProjectId(7L, "p9")).thenReturn("p1"); // 먼저 저장된 번호

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(cleanup).engineProject(7L, "p9");
    }

    @Test
    void 저장하다_제안이_사라졌으면_만든_발표_건을_지우고_에러를_올림() { // 첫 분석 중에 제안이 지워진 경우
        when(proposal.getEngineProjectId()).thenReturn(null);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p1");
        when(attemptService.saveEngineProjectId(7L, "p1"))
                .thenThrow(new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND));

        assertThatThrownBy(() -> linker.ensureProject(7L))
                .isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.PROPOSAL_NOT_FOUND);
        verify(cleanup).engineProject(7L, "p1");
    }

    @Test
    void 정리_기록마저_실패하면_저장_오류에_첨부한다() {
        var saveFailure = new BusinessException(ErrorCode.PROPOSAL_NOT_FOUND);
        var cleanupFailure = new IllegalStateException("cleanup failed");
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p1");
        when(attemptService.saveEngineProjectId(7L, "p1")).thenThrow(saveFailure);
        doThrow(cleanupFailure).when(cleanup).engineProject(7L, "p1");

        assertThatThrownBy(() -> linker.ensureProject(7L)).isSameAs(saveFailure);
        assertThat(saveFailure.getSuppressed()).containsExactly(cleanupFailure);
    }

    // ── 발표 자료 (안건 6 ②): 분석을 시작할 때 최신 발표 자료를 엔진 발표 건에 보냄 ──

    // 엔진 호출은 가짜라 파일 내용은 안 읽음. 다 쓰면 close로 지우는데, 없는 파일이라 지울 것도 없음
    private static final Path NO_FILE = Path.of("시험용-없는-임시-파일");

    private final DocumentFile slidesV2 = new DocumentFile("발표자료.pptx", 2, NO_FILE);

    @ParameterizedTest
    @EnumSource(value = DocumentType.class, names = {"SLIDES", "RFP", "PROPOSAL_DOC"})
    void 문서_자리가_없으면_최신_문서_없이_분석을_계속하지_않는다(DocumentType type) {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(documentService.findLatestVersion(7L, type)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, type))
                .thenThrow(new BusinessException(ErrorCode.DOCUMENT_PROCESSING_BUSY));
        assertThatThrownBy(() -> linker.ensureProject(7L))
                .isInstanceOf(BusinessException.class).extracting("errorCode")
                .isEqualTo(ErrorCode.DOCUMENT_PROCESSING_BUSY);
        verify(attemptService, never()).saveEngineSlidesVersion(anyLong(), anyString(), any(), any());
        verify(attemptService, never()).saveEngineTextVersion(anyLong(), anyString(), any(), any(), any());
    }

    @Test
    void 발표_자료_처음_연결하면_최신_발표_자료를_보내고_버전을_남김() {
        when(proposal.getEngineProjectId()).thenReturn(null);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p1");
        when(attemptService.saveEngineProjectId(7L, "p1")).thenReturn("p1");
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV2));

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient).uploadSlides("p1", slidesV2);
        verify(attemptService).saveEngineSlidesVersion(7L, "p1", null, 2);
    }

    @Test
    void 제안서_추출_시간초과는_빈_본문을_저장하지_않고_재시도를_요청한다() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(documentService.findLatestVersion(7L, DocumentType.PROPOSAL_DOC)).thenReturn(Optional.of(3));
        when(documentService.findLatestFile(7L, DocumentType.PROPOSAL_DOC)).thenReturn(Optional.of(rfpV3));
        when(engineClient.extractText(rfpV3)).thenThrow(new BusinessException(ErrorCode.ENGINE_TIMEOUT));
        assertThatThrownBy(() -> linker.ensureProject(7L)).isInstanceOf(BusinessException.class)
                .extracting("errorCode").isEqualTo(ErrorCode.ENGINE_TIMEOUT);
        verify(engineClient, never()).updateProjectText(anyString(), any(), anyString());
        verify(attemptService, never()).saveEngineTextVersion(anyLong(), anyString(), any(), any(), any());
    }

    @Test
    void 발표_자료를_보낸_뒤_받아_둔_임시_파일을_지움(@org.junit.jupiter.api.io.TempDir Path dir) throws Exception {
        Path temp = java.nio.file.Files.write(dir.resolve("document-1.pptx"), new byte[]{1});
        DocumentFile file = new DocumentFile("발표자료.pptx", 2, temp);
        when(proposal.getEngineProjectId()).thenReturn(null);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p1");
        when(attemptService.saveEngineProjectId(7L, "p1")).thenReturn("p1");
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(file));
        doThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE)).when(engineClient).uploadSlides("p1", file);

        linker.ensureProject(7L); // 보내기가 실패해도

        assertThat(temp).doesNotExist(); // 임시 파일은 지움
    }

    @Test
    void 발표_자료_이미_보낸_버전이면_다시_보내지_않음() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineSlidesVersion()).thenReturn(2);
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV2));

        linker.ensureProject(7L);
        verify(engineClient, never()).uploadSlides(anyString(), any());
        verify(documentService, never()).findLatestFile(any(), any()); // 같은 버전이면 파일을 읽지도 않음
    }

    private void givenOldParserForV2() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.NEEDS_SLIDE_REEXTRACTION);
        when(proposal.getEngineSlidesVersion()).thenReturn(2);
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV2));
    }

    @Test
    void 이미_보낸_파일은_엔진이_구_파서로_읽은_경우에만_다시_꺼냄() {
        givenOldParserForV2();
        when(engineClient.updateProject("p1", "신사업 제안", 15))
                .thenReturn(ProjectSync.NEEDS_SLIDE_REEXTRACTION, ProjectSync.LINKED);
        linker.ensureProject(7L);
        linker.ensureProject(7L);

        verify(documentService).findLatestFile(7L, DocumentType.SLIDES);
        verify(engineClient).reextractSlides("p1", slidesV2);
        verify(engineClient, never()).uploadSlides(anyString(), any());
        verify(attemptService, never()).saveEngineSlidesVersion(anyLong(), anyString(), any(), any());
    }

    @Test
    void 재추출_요청_일시_실패면_다음_회차에서_재시도() {
        givenOldParserForV2();
        doThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE)).doNothing()
                .when(engineClient).reextractSlides("p1", slidesV2);
        linker.ensureProject(7L);
        linker.ensureProject(7L);

        verify(engineClient, times(2)).reextractSlides("p1", slidesV2);
        verify(engineClient, never()).clearSlides(anyString());
    }

    @Test
    void 같은_파일을_재추출하지_못해도_편집한_대본을_지우지_않음() {
        givenOldParserForV2();
        doThrow(new BusinessException(ErrorCode.DOCUMENT_TEXT_UNREADABLE))
                .when(engineClient).reextractSlides("p1", slidesV2);

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient, never()).clearSlides(anyString());
    }

    @Test
    void 버전을_조회한_뒤_자료가_교체됐으면_읽은_파일로_새_업로드() {
        givenOldParserForV2();
        DocumentFile replacement = new DocumentFile("새자료.pdf", 3, NO_FILE);
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(replacement));
        linker.ensureProject(7L);

        verify(engineClient).uploadSlides("p1", replacement);
        verify(attemptService).saveEngineSlidesVersion(7L, "p1", 2, 3);
        verify(engineClient, never()).reextractSlides(anyString(), any());
    }

    @Test
    void 재추출_필요해도_자료가_삭제됐으면_비우기만_함() {
        givenOldParserForV2();
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.empty());
        linker.ensureProject(7L);

        verify(engineClient).clearSlides("p1");
        verify(documentService, never()).findLatestFile(7L, DocumentType.SLIDES);
        verify(attemptService).saveEngineSlidesVersion(7L, "p1", 2, null);
    }

    @Test
    void 발표_자료_새_버전을_올렸으면_다시_보냄() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineSlidesVersion()).thenReturn(1); // 예전에 v1을 보냄
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV2));

        linker.ensureProject(7L);
        verify(engineClient).uploadSlides("p1", slidesV2);
        verify(attemptService).saveEngineSlidesVersion(7L, "p1", 1, 2);
    }

    @Test
    void 발표_자료_발표_건을_새로_만들었으면_예전에_보낸_버전과_상관없이_보냄() { // 엔진 데이터 초기화 등
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.MISSING);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p2");
        when(attemptService.replaceEngineProjectId(7L, "p1", "p2")).thenReturn("p2");
        when(proposal.getEngineSlidesVersion()).thenReturn(2); // 예전 발표 건(p1)에 보낸 버전 — 새 발표 건에는 없음
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV2));

        assertThat(linker.ensureProject(7L)).isEqualTo("p2");
        verify(engineClient).uploadSlides("p2", slidesV2);
    }

    @Test
    void 발표_자료_보내기가_실패해도_분석은_계속하고_버전을_남기지_않음() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineSlidesVersion()).thenReturn(null);
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV2));
        doThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE)).when(engineClient).uploadSlides("p1", slidesV2);

        assertThat(linker.ensureProject(7L)).isEqualTo("p1"); // 예외가 밖으로 나오지 않음
        verify(engineClient, never()).clearSlides(anyString()); // 연결 실패는 파일 문제가 아니라 비우지 않음
        verify(attemptService, never()).saveEngineSlidesVersion(anyLong(), anyString(), any(), anyInt());
    }

    @Test
    void 발표_자료_파일을_못_읽어도_분석은_계속하고_버전을_남기지_않음() { // DB 줄은 있는데 파일이 사라짐 (재배포 등)
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineSlidesVersion()).thenReturn(null);
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES))
                .thenThrow(new BusinessException(ErrorCode.DOCUMENT_NOT_FOUND));

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient, never()).uploadSlides(anyString(), any());
        verify(attemptService, never()).saveEngineSlidesVersion(anyLong(), anyString(), any(), anyInt());
    }

    @Test
    void 발표_자료_파일을_엔진이_못_읽으면_발표_건의_발표_자료를_비우고_그_버전을_기록함() { // 망가진 파일·글꼴이 깨진 PDF (#100)
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineSlidesVersion()).thenReturn(1); // 예전에 v1을 보냄 → 엔진에 남아 있음
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV2));
        doThrow(new BusinessException(ErrorCode.DOCUMENT_TEXT_UNREADABLE)).when(engineClient).uploadSlides("p1", slidesV2);

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient).clearSlides("p1"); // 옛 v1 슬라이드·대본을 지움
        verify(attemptService).saveEngineSlidesVersion(7L, "p1", 1, 2); // 다음 분석 때 같은 파일을 또 안 보냄
    }

    @Test
    void 발표_자료_비우기도_실패하면_버전을_남기지_않음() { // 다음 분석 때 다시 시도
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineSlidesVersion()).thenReturn(1);
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV2));
        doThrow(new BusinessException(ErrorCode.DOCUMENT_TEXT_UNREADABLE)).when(engineClient).uploadSlides("p1", slidesV2);
        doThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE)).when(engineClient).clearSlides("p1");

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(attemptService, never()).saveEngineSlidesVersion(anyLong(), anyString(), any(), anyInt());
    }

    // ── 문서 글 (RFP·제안서, #91): 엔진이 파일에서 글을 뽑고(/api/extract) 그 글을 발표 건에 넣음 ──

    private final DocumentFile rfpV3 = new DocumentFile("제안요청서.pdf", 3, NO_FILE);

    @Test
    void 문서_글_RFP를_처음_보내면_글을_뽑아_발표_건에_넣고_버전을_남김() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineRfpVersion()).thenReturn(null);
        when(documentService.findLatestVersion(7L, DocumentType.RFP)).thenReturn(Optional.of(3));
        when(documentService.findLatestFile(7L, DocumentType.RFP)).thenReturn(Optional.of(rfpV3));
        when(engineClient.extractText(rfpV3)).thenReturn("평가항목 | 배점");

        linker.ensureProject(7L);
        verify(engineClient).updateProjectText("p1", DocumentType.RFP, "평가항목 | 배점");
        verify(attemptService).saveEngineTextVersion(7L, "p1", DocumentType.RFP, null, 3);
    }

    @Test
    void 문서_글_제안서는_제안서_칸으로_보냄() {
        DocumentFile proposalDoc = new DocumentFile("제안서.docx", 1, NO_FILE);
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineProposalDocVersion()).thenReturn(null);
        when(documentService.findLatestVersion(7L, DocumentType.PROPOSAL_DOC)).thenReturn(Optional.of(1));
        when(documentService.findLatestFile(7L, DocumentType.PROPOSAL_DOC)).thenReturn(Optional.of(proposalDoc));
        when(engineClient.extractText(proposalDoc)).thenReturn("우리 제안");

        linker.ensureProject(7L);
        verify(engineClient).updateProjectText("p1", DocumentType.PROPOSAL_DOC, "우리 제안");
        verify(attemptService).saveEngineTextVersion(7L, "p1", DocumentType.PROPOSAL_DOC, null, 1);
    }

    @Test
    void 문서_글_이미_보낸_버전이면_파일도_안_읽고_안_보냄() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineRfpVersion()).thenReturn(3);
        when(documentService.findLatestVersion(7L, DocumentType.RFP)).thenReturn(Optional.of(3));

        linker.ensureProject(7L);
        verify(documentService, never()).findLatestFile(7L, DocumentType.RFP);
        verify(engineClient, never()).extractText(any());
    }

    @Test
    void 문서_글_파일에서_글을_못_읽으면_빈_글로_덮고_그_버전을_기록함() { // 스캔 PDF·깨진 파일 (엔진 400, #98 리뷰 1번)
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineRfpVersion()).thenReturn(2); // 예전에 v2 글을 보냄 → 엔진에 남아 있음
        when(documentService.findLatestVersion(7L, DocumentType.RFP)).thenReturn(Optional.of(3));
        when(documentService.findLatestFile(7L, DocumentType.RFP)).thenReturn(Optional.of(rfpV3));
        when(engineClient.extractText(rfpV3)).thenThrow(new BusinessException(ErrorCode.DOCUMENT_TEXT_UNREADABLE));

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient).updateProjectText("p1", DocumentType.RFP, ""); // 옛 v2 글을 지움
        verify(attemptService).saveEngineTextVersion(7L, "p1", DocumentType.RFP, 2, 3); // 다음 분석 때 같은 파일을 또 안 보냄
    }

    @Test
    void 문서_글_엔진에_연결이_안_되면_분석은_계속하고_넣지도_기록하지도_않음() { // 다음 분석 때 다시 시도
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineRfpVersion()).thenReturn(null);
        when(documentService.findLatestVersion(7L, DocumentType.RFP)).thenReturn(Optional.of(3));
        when(documentService.findLatestFile(7L, DocumentType.RFP)).thenReturn(Optional.of(rfpV3));
        when(engineClient.extractText(rfpV3)).thenThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE));

        assertThat(linker.ensureProject(7L)).isEqualTo("p1");
        verify(engineClient, never()).updateProjectText(anyString(), any(), anyString());
        verify(attemptService, never()).saveEngineTextVersion(anyLong(), anyString(), any(), any(), anyInt());
    }

    @Test
    void 문서_글_발표_건을_새로_만들었으면_기록된_RFP_버전과_상관없이_다시_보냄() { // #98 리뷰 3번
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.MISSING);
        when(engineClient.createProject("신사업 제안", 15)).thenReturn("p2");
        when(attemptService.replaceEngineProjectId(7L, "p1", "p2")).thenReturn("p2");
        when(proposal.getEngineRfpVersion()).thenReturn(3); // 예전 발표 건(p1)에 보낸 버전 — 새 발표 건(p2)에는 없음
        when(documentService.findLatestVersion(7L, DocumentType.RFP)).thenReturn(Optional.of(3));
        when(documentService.findLatestFile(7L, DocumentType.RFP)).thenReturn(Optional.of(rfpV3));
        when(engineClient.extractText(rfpV3)).thenReturn("평가항목 | 배점");

        assertThat(linker.ensureProject(7L)).isEqualTo("p2");
        verify(engineClient).updateProjectText("p2", DocumentType.RFP, "평가항목 | 배점");
    }

    // ── 꼭 전달할 메시지: 버전 기록 없이 분석마다 보냄 ──

    @Test
    void 분석마다_저장된_메시지를_엔진에_보냄() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        List<KeyMessage> messages = List.of(KeyMessage.added(proposal, 0, "보안 인증 확보", KeyMessageSource.USER, null, null));
        when(keyMessageService.findForEngine(7L)).thenReturn(messages);

        linker.ensureProject(7L);

        verify(engineClient).updateProjectMessages("p1", messages);
    }

    @Test
    void 메시지가_없어도_빈_목록을_보내_엔진에_남은_메시지를_지움() { // 자동 추출이 엔진에 저장해 둔 것·예전 목록
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(keyMessageService.findForEngine(7L)).thenReturn(List.of());

        linker.ensureProject(7L);

        verify(engineClient).updateProjectMessages("p1", List.of());
    }

    @Test
    void 메시지를_못_보내도_분석은_계속함() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        doThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE))
                .when(engineClient).updateProjectMessages(anyString(), any());

        assertThat(linker.ensureProject(7L)).isEqualTo("p1"); // 예외가 밖으로 나오지 않음
    }

    // ── 스크립트 화면에서 고친 스크립트 ──

    @Test
    void 고친_스크립트가_있으면_발표_자료를_보낸_다음에_엔진에_보냄() { // 자료를 올리면 엔진이 노트로 스크립트를 덮어서 순서가 중요
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(2));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV2));
        when(scriptService.findForEngine(7L)).thenReturn(Optional.of("[슬라이드 1]\n안녕하십니까."));

        linker.ensureProject(7L);

        InOrder order = inOrder(engineClient);
        order.verify(engineClient).uploadSlides("p1", slidesV2);
        order.verify(engineClient).updateProjectScript("p1", "[슬라이드 1]\n안녕하십니까.");
    }

    @Test
    void 보낼_스크립트가_없으면_엔진_스크립트를_그대로_둠() { // 화면을 안 열었거나 옛 자료의 스크립트 → 엔진의 노트 스크립트 유지
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);

        linker.ensureProject(7L);

        verify(engineClient, never()).updateProjectScript(anyString(), anyString());
    }

    @Test
    void 스크립트를_못_보내도_분석은_계속함() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(scriptService.findForEngine(7L)).thenReturn(Optional.of("[슬라이드 1]\n안녕하십니까."));
        doThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE))
                .when(engineClient).updateProjectScript(anyString(), anyString());

        assertThat(linker.ensureProject(7L)).isEqualTo("p1"); // 예외가 밖으로 나오지 않음
        verify(engineClient).updateProjectMessages("p1", List.of()); // 뒤의 메시지 보내기도 그대로
    }

    // ── 지운 문서 (자료 올리기 ✕): 엔진에 남은 예전 자료로 분석하지 않게 ──

    @Test
    void 지운_발표_자료가_엔진에_남아_있으면_비우고_기록을_지움() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineSlidesVersion()).thenReturn(0); // 지울 때 표시됨 (예전에 보냄)

        linker.ensureProject(7L);
        verify(engineClient).clearSlides("p1");
        verify(attemptService).saveEngineSlidesVersion(7L, "p1", 0, null);
    }

    @Test
    void 보낸_적_없는_발표_자료는_지워도_엔진을_건드리지_않음() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);

        linker.ensureProject(7L);
        verify(engineClient, never()).clearSlides(anyString());
        verify(engineClient, never()).updateProjectText(anyString(), any(), anyString());
    }

    @Test
    void 지운_뒤_다시_올린_발표_자료_v1은_예전에_v1을_보냈어도_다시_보냄() { // 다시 올리면 버전이 1부터라 0 표시로 구분
        DocumentFile slidesV1 = new DocumentFile("새발표자료.pptx", 1, NO_FILE);
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineSlidesVersion()).thenReturn(0);
        when(documentService.findLatestVersion(7L, DocumentType.SLIDES)).thenReturn(Optional.of(1));
        when(documentService.findLatestFile(7L, DocumentType.SLIDES)).thenReturn(Optional.of(slidesV1));

        linker.ensureProject(7L);
        verify(engineClient).uploadSlides("p1", slidesV1);
        verify(attemptService).saveEngineSlidesVersion(7L, "p1", 0, 1);
    }

    @Test
    void 지운_RFP가_엔진에_남아_있으면_빈_글로_덮고_기록을_지움() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineRfpVersion()).thenReturn(0);

        linker.ensureProject(7L);
        verify(engineClient).updateProjectText("p1", DocumentType.RFP, "");
        verify(attemptService).saveEngineTextVersion(7L, "p1", DocumentType.RFP, 0, null);
    }

    @Test
    void 지운_발표_자료_비우기가_실패하면_기록을_남겨_다음_분석_때_다시() {
        when(proposal.getEngineProjectId()).thenReturn("p1");
        when(engineClient.updateProject("p1", "신사업 제안", 15)).thenReturn(ProjectSync.LINKED);
        when(proposal.getEngineSlidesVersion()).thenReturn(0);
        org.mockito.Mockito.doThrow(new BusinessException(ErrorCode.ENGINE_UNAVAILABLE)).when(engineClient).clearSlides("p1");

        assertThat(linker.ensureProject(7L)).isEqualTo("p1"); // 분석은 계속
        verify(attemptService, never()).saveEngineSlidesVersion(org.mockito.ArgumentMatchers.anyLong(), anyString(), any(), any());
    }
}
