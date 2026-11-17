package com.captainq.coach.engine.dto;

import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

import java.time.LocalDateTime;

import static org.assertj.core.api.Assertions.assertThat;

// 엔진 JSON 이름 ↔ 우리 이름 연결을 고정하는 테스트. 엔진 형식이 바뀌면 여기서 바로 깨짐
class EngineReportMappingTest {

    private final JsonMapper jsonMapper = JsonMapper.builder().build();

    @Test
    void 목록_한_줄의_엔진_이름이_우리_이름으로_연결됨() {
        String json = """
                {"id": "20261109-055010-9f09", "status": "DONE", "attemptId": null,
                 "title": "동영상 2026. 11. 5. 오후 1.54", "created": "2026-11-09T14:50:10+09:00",
                 "duration": 303.5, "total": 4.1, "sample": false, "project_id": "proj-1",
                 "items": {"speech_rate": 3.0, "delivery": 5.0, "structure": null}}
                """;

        EngineReportRow row = jsonMapper.readValue(json, EngineReportRow.class);

        assertThat(row.engineReportId()).isEqualTo("20261109-055010-9f09");
        assertThat(row.status()).isEqualTo("DONE");
        assertThat(row.durationSec()).isEqualTo(303.5);
        assertThat(row.totalScore()).isEqualTo(4.1);
        assertThat(row.engineProjectId()).isEqualTo("proj-1");
        assertThat(row.scoresByItem()).containsEntry("speech_rate", 3.0).containsEntry("structure", null);
    }

    @Test
    void 연습_시각은_한국_시간으로_바꿔_씀() {
        // 엔진은 +09:00으로 보내지만 Jackson은 같은 순간을 UTC(05:50Z)로 담음 → 그대로 쓰면 9시간 틀림
        String json = """
                {"id": "r1", "created": "2026-11-09T14:50:10+09:00"}
                """;

        EngineReportRow row = jsonMapper.readValue(json, EngineReportRow.class);

        assertThat(row.createdAtInSeoul()).isEqualTo(LocalDateTime.of(2026, 11, 9, 14, 50, 10));
    }

    @Test
    void 리포트_원본에서_가져오기에_쓰는_칸만_읽음() {
        String json = """
                {"schemaVersion": "1.1", "status": "DONE", "id": "r1", "created": "2026-11-09T14:50:10+09:00",
                 "duration": 303.5, "project_id": null, "rubric_version": "0.6", "total": 4.1,
                 "findings": [{"code": "FAST_SPEECH"}], "transcript": [{"t": 0.0}]}
                """;

        EngineReportHeader header = jsonMapper.readValue(json, EngineReportHeader.class);

        assertThat(header.engineReportId()).isEqualTo("r1");
        assertThat(header.rubricVersion()).isEqualTo("0.6");
        assertThat(header.totalScore()).isEqualTo(4.1);
        assertThat(header.engineProjectId()).isNull();
        assertThat(header.isSupportedSchema()).isTrue();
        assertThat(header.isDone()).isTrue();
    }

    @Test
    void 형식_2_x와_실패_리포트는_가져올_수_없음() {
        EngineReportHeader newFormat = jsonMapper.readValue("""
                {"schemaVersion": "2.0", "status": "DONE", "id": "r1"}
                """, EngineReportHeader.class);
        EngineReportHeader failed = jsonMapper.readValue("""
                {"schemaVersion": "1.1", "status": "FAILED", "id": "r2"}
                """, EngineReportHeader.class);
        EngineReportHeader legacy = jsonMapper.readValue("""
                {"id": "r3", "total": 3.8}
                """, EngineReportHeader.class);

        assertThat(newFormat.isSupportedSchema()).isFalse();
        assertThat(failed.isDone()).isFalse();
        // 옛 리포트는 schemaVersion·status 칸이 둘 다 없음 → 가져올 수 있어야 함
        assertThat(legacy.isSupportedSchema()).isTrue();
        assertThat(legacy.isDone()).isTrue();
    }
}
