// 분석 실패 문구 — 창은 이유 + 할 일(describeFail), 헤더 알림은 이유만(describeFailCause)
import { describe, expect, it } from 'vitest';
import { describeFail, describeFailCause } from './attemptHistory';

describe('describeFail', () => {
  it('예전과 같은 문장 (이유. 할 일)', () => {
    expect(describeFail('VIDEO_UNREADABLE', 'RECORDING')).toBe(
      '녹화한 영상을 읽지 못했어요. 다시 발표해 주세요.',
    );
    expect(describeFail('VIDEO_UNREADABLE', 'UPLOAD')).toBe(
      '영상 파일을 읽지 못했어요. mp4로 저장해서 다시 올려 주세요.',
    );
    expect(describeFail('UPLOAD_INCOMPLETE', 'UPLOAD')).toBe(
      '영상이 끝까지 올라가지 않았어요. 다시 올려 주세요.',
    );
    expect(describeFail(null, 'UPLOAD')).toBe('영상을 분석하지 못했어요. 다시 올려 주세요.');
  });
});

describe('describeFailCause', () => {
  it('이유만, 끝 마침표 없이 (알림의 작은 글씨)', () => {
    expect(describeFailCause('VIDEO_UNREADABLE', 'RECORDING')).toBe('녹화한 영상을 읽지 못했어요');
    expect(describeFailCause('ANALYSIS_FAILED', 'UPLOAD')).toBe(
      '영상을 분석하는 중에 문제가 생겼어요',
    );
    expect(describeFailCause(null, 'RECORDING')).toBe('영상을 분석하지 못했어요');
  });
});
