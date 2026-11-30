package com.captainq.coach.attempt.dto;

import java.util.List;

/**
 * 장별 시간 · 말 빠르기 막대 (피그마 v5 영상 다시 보기 아래 div.slide-speed).
 * 엔진 report.json의 slides[](장마다 시작·끝·고칠 점 수, 형식 1.5부터 장별 말 속도)와 series.spm(1초마다 말 속도)에서 만듦.
 * 장 구분이 없는 리포트(발표 자료·스크립트 없이 분석)면 ReportView.slideTimeline이 null
 */
public record SlideTimeline(
        Double durationSec,     // 영상 길이 — 막대 전체 폭, 아래 눈금 "0:00 … 16:20"
        int fastSpm,            // 이보다 빠른 구간은 주황 (기준표 발화 속도 만점 범위의 위쪽 끝)
        int barSec,             // 막대 하나가 몇 초인지 (speedBars 칸 하나)
        boolean estimated,      // 장 구분을 대본으로 추정했는지 (업로드 영상). 화면에 "추정" 안내
        List<SlideSpan> slides  // 엔진 순서: 발표한 시각 순, 대본으로 추정했으면 장 번호 순 (건너뛴 장은 시각 null). 같은 장으로 돌아가면 두 번 나옴
) {

    public record SlideSpan(
            int order,              // 1부터, 목록 안 순서. 같은 장이 두 번 나올 수 있어서 화면은 이것으로 칸을 구분
            Integer page,           // 발표 자료 쪽 번호. 영상에서 장을 찾았는데 몇 쪽인지 못 알아보면 null → 화면 "?장"
            String title,           // 장 제목. 모르면 null
            Double startSec,        // 시작 시각. 말하지 않고 넘긴 장이면 null
            Double endSec,
            Double durationSec,     // 이 장에 쓴 시간 — 막대 폭
            int improveCount,       // 이 장의 고칠 점 수 → 1개 이상이면 장을 주황으로
            Integer spm,            // 이 장의 평균 말 속도 (형식 1.5). 없으면 null
            boolean skipped,        // 대사를 하나도 말하지 않은 장 (추정일 때만)
            List<Integer> speedBars // barSec초마다 평균 말 속도, 시간 순. 그 칸에 말이 없으면 null
    ) {}
}
