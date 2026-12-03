package com.captainq.coach.script;

import com.captainq.coach.keymessage.KeyMessage;
import com.captainq.coach.script.dto.ScriptImportedFile;
import com.captainq.coach.script.dto.ScriptKeywordResponse;
import com.captainq.coach.script.dto.ScriptSlideResponse;
import com.captainq.coach.script.dto.ScriptView;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.function.Function;

/**
 * 스크립트 줄과 핵심 키워드로 화면 값(ScriptView)을 만드는 계산 (DB를 안 봄 → 단위 테스트 대상).
 * 키워드가 들어 있는지는 공백·줄바꿈을 뺀 글자가 그대로 들어 있는지만 봄 (띄어쓰기는 달라도 되고, 표현이 다르면 못 찾음).
 * 키워드가 문장이라 이 판정은 거칠다 — 뜻으로 보는 판정은 엔진 일 (#155 리뷰)
 */
@Component
public class ScriptAssembler {

    // 1초에 말하는 글자 수 (공백 제외). 발표 속도 분당 300자쯤으로 잡음
    static final int CHARS_PER_SEC = 5;

    // imageUrlOf: 스크립트 줄 → 그 장의 그림 주소 (없으면 null). 주소를 만드는 일은 저장소 일이라 밖(ScriptService)에서 받음
    // slidesKey: 지금 올려 둔 발표 자료의 표시 (없으면 null), importedFile: 마지막으로 올린 발표 대본 (없으면 null) — 둘 다 그대로 응답에 실음
    public ScriptView assemble(List<ScriptSlide> slides, List<KeyMessage> keyMessages, Integer presentationMinutes,
                               Function<ScriptSlide, String> imageUrlOf, String slidesKey,
                               ScriptImportedFile importedFile) {
        Integer limitSec = presentationMinutes == null ? null : presentationMinutes * 60;
        Integer recommendedSec = recommendSec(limitSec, slides.size());

        List<ScriptSlideResponse> slideResponses = slides.stream()
                .map(slide -> new ScriptSlideResponse(slide.getSlideNo(), slide.getTitle(), slide.getSourceText(),
                        imageUrlOf.apply(slide), slide.getText(), slide.isAiDraft(), estimateSec(slide.getText()), recommendedSec,
                        countKeywords(slide, keyMessages)))
                .toList();
        List<ScriptKeywordResponse> keywords = keyMessages.stream()
                .map(message -> {
                    List<Integer> slideNos = findSlideNos(slides, message.getText());
                    return new ScriptKeywordResponse(message.getId(), message.getText(), slideNos,
                            coachingSlideNo(slides, slideNos, message), null); // 엔진 ID는 ScriptKeywordIds가 트랜잭션 밖에서 붙임
                })
                .toList();
        int estimatedTotalSec = slideResponses.stream().mapToInt(ScriptSlideResponse::estimatedSec).sum();
        return new ScriptView(slideResponses, keywords, estimatedTotalSec, limitSec, slidesKey, importedFile);
    }

    // 글을 말하는 데 걸리는 예상 시간(초). 공백을 뺀 글자 수 ÷ 5, 올림. 빈 글이면 0
    // AI 코치 추천 문장의 예상 초도 이걸로 셈 (넣은 뒤 스크립트 화면 예상 시간이 같은 만큼 늘게, 12/1 인서 님·은주 님과 정함)
    public int estimateSec(String text) {
        int length = compact(text).length();
        return (length + CHARS_PER_SEC - 1) / CHARS_PER_SEC;
    }

    // 한 장의 권장 시간(초) = 제한 시간 ÷ 장 수 (내림). 제한 시간이 없거나 장이 없으면 null
    Integer recommendSec(Integer limitSec, int slideCount) {
        if (limitSec == null || slideCount == 0) {
            return null;
        }
        return limitSec / slideCount;
    }

    // 그 키워드가 글에 들어 있는 장 번호들 (장 번호 순서). 어느 장에도 없으면 빈 리스트
    List<Integer> findSlideNos(List<ScriptSlide> slides, String keyword) {
        return slides.stream()
                .filter(slide -> includes(slide.getText(), keyword))
                .map(ScriptSlide::getSlideNo)
                .toList();
    }

    /**
     * 사전 코칭을 붙일 장 — CoachingContextReader와 같은 규칙: 글이 있는 첫 장, 없으면 엔진이 메시지를 뽑을 때 정한 장이 지금 대본에 있을 때만.
     * 엔진이 뽑은 메시지는 대본에 글자 그대로 없을 때가 많아서 slideNos만으로는 어느 장에도 안 붙음 (W9). slideNos(키워드 확인)는 그대로 둠
     */
    Integer coachingSlideNo(List<ScriptSlide> slides, List<Integer> slideNos, KeyMessage message) {
        if (!slideNos.isEmpty()) {
            return slideNos.getFirst();
        }
        return slides.stream()
                .map(ScriptSlide::getSlideNo)
                .filter(slideNo -> slideNo.equals(message.getSlide()))
                .findFirst()
                .orElse(null);
    }

    // 이 장의 글에 들어 있는 키워드 수
    int countKeywords(ScriptSlide slide, List<KeyMessage> keyMessages) {
        return (int) keyMessages.stream()
                .filter(message -> includes(slide.getText(), message.getText()))
                .count();
    }

    // 글에 키워드가 들어 있는지 — 양쪽의 공백·줄바꿈을 빼고 비교. 빈 키워드는 없는 것으로 봄
    static boolean includes(String text, String keyword) {
        String compactKeyword = compact(keyword);
        return !compactKeyword.isEmpty() && compact(text).contains(compactKeyword);
    }

    private static String compact(String text) {
        return text.replaceAll("\\s", "");
    }
}
