package com.captainq.coach.attempt;

import com.captainq.coach.global.exception.BusinessException;
import com.captainq.coach.global.exception.ErrorCode;
import tools.jackson.core.StreamReadConstraints;
import tools.jackson.core.json.JsonFactory;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.JsonNode;
import java.io.InputStream;
import tools.jackson.databind.node.ObjectNode;

final class TimelineLimits {
    static final int MAX_SECONDS = 7200;
    static final int MAX_SLIDES = 2000;
    static final int MAX_BYTES = 50 * 1024 * 1024;
    private static final int MAX_FRAMES = 72_001;
    private static final int MAX_FRAMES_PER_SECOND = 20;

    private static final JsonMapper INPUT = JsonMapper.builder(JsonFactory.builder()
            .streamReadConstraints(StreamReadConstraints.builder().maxDocumentLength(MAX_BYTES)
                    .maxNestingDepth(32).maxTokenCount(2_000_000).maxNumberLength(64)
                    .maxNameLength(256).maxStringLength(128 * 1024).build()).build()).build();

    static ObjectNode read(InputStream stream) {
        return validate(INPUT.readTree(stream));
    }

    private TimelineLimits() {}

    static ObjectNode validate(JsonNode root) {
        if (!(root instanceof ObjectNode object)) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        validateTimes(object.get("slides"), MAX_SLIDES, false);
        validateTimes(object.get("frames"), MAX_FRAMES, true);
        return object;
    }

    private static void validateTimes(JsonNode rows, int maxCount, boolean frames) {
        if (rows == null || rows.isNull()) {
            return;
        }
        if (!rows.isArray() || rows.size() > maxCount) {
            throw new BusinessException(ErrorCode.INVALID_INPUT);
        }
        double previous = -1;
        int index = 0;
        for (JsonNode row : rows) {
            JsonNode time = row.path("t");
            double seconds = time.asDouble(-1);
            if (!time.isNumber() || !validSecond(seconds) || seconds < previous) {
                throw new BusinessException(ErrorCode.INVALID_INPUT);
            }
            if (!frames) {
                JsonNode end = row.get("end");
                if (end != null && (!end.isNumber() || !validSecond(end.asDouble()) || end.asDouble() < seconds)) {
                    throw new BusinessException(ErrorCode.INVALID_INPUT);
                }
                for (String field : java.util.List.of("n", "page")) {
                    JsonNode page = row.get(field);
                    if (page != null && !page.isNull() && (!page.isIntegralNumber() || !page.canConvertToInt()
                            || page.asInt() < 1 || page.asInt() > MAX_SLIDES)) {
                        throw new BusinessException(ErrorCode.INVALID_INPUT);
                    }
                }
            }
            if (frames && index >= MAX_FRAMES_PER_SECOND
                    && seconds - rows.get(index - MAX_FRAMES_PER_SECOND).path("t").asDouble() < 1.0 - 1e-9) {
                throw new BusinessException(ErrorCode.INVALID_INPUT);
            }
            previous = seconds;
            index++;
        }
    }

    static boolean validSecond(double seconds) {
        return Double.isFinite(seconds) && seconds >= 0 && seconds <= MAX_SECONDS;
    }
}
