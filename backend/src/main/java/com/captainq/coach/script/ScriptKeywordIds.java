package com.captainq.coach.script;

import com.captainq.coach.keymessage.EngineMessageIds;
import com.captainq.coach.script.dto.ScriptKeywordResponse;
import com.captainq.coach.script.dto.ScriptView;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.util.ArrayList;
import java.util.List;

/**
 * 스크립트 화면 키워드에 엔진 메시지 ID(messageId)를 붙임. 사전 코칭(#330, C9)이 이 ID로 coaching-plan을 부름.
 * 엔진을 부르니 트랜잭션 밖(컨트롤러 바로 아래)에서 부름 — 스크립트 조회·한 장 저장 둘 다 (저장 응답으로 화면 값을 덮어써서)
 */
@Component
@RequiredArgsConstructor
public class ScriptKeywordIds {

    private final EngineMessageIds engineMessageIds;

    public ScriptView attach(Long proposalId, ScriptView view) {
        List<ScriptKeywordResponse> keywords = view.keywords();
        List<String> ids = engineMessageIds.idsFor(proposalId,
                keywords.stream().map(ScriptKeywordResponse::text).toList());
        List<ScriptKeywordResponse> attached = new ArrayList<>();
        for (int i = 0; i < keywords.size(); i++) {
            ScriptKeywordResponse keyword = keywords.get(i);
            attached.add(new ScriptKeywordResponse(keyword.id(), keyword.text(), keyword.slideNos(), keyword.coachingSlideNo(), ids.get(i)));
        }
        return new ScriptView(view.slides(), attached, view.estimatedTotalSec(), view.limitSec(), view.slidesKey(),
                view.importedFile());
    }
}
