// 실시간 발표 버튼 줄 규칙 — 상태마다 보일 버튼(getLiveControls), 나갈 때 물을지(isTakeAtRisk·shouldWarnBeforeUnload)
import { describe, expect, it } from 'vitest';
import {
  getLiveControls,
  isCountingDown,
  isTakeAtRisk,
  shouldConfirmRetake,
  shouldWarnBeforeUnload,
  type LiveControlInput,
} from './liveControls';

const BASE: LiveControlInput = {
  recorderState: 'idle',
  isCounting: false,
  isFinishing: false,
  hasTake: false,
  isSending: false,
  finishFailed: false,
  uploadFailed: false,
  canRestart: false,
};

function input(patch: Partial<LiveControlInput>): LiveControlInput {
  return { ...BASE, ...patch };
}

describe('getLiveControls', () => {
  it('시작 전에는 발표 시작하기, 세는 중에는 취소·바로 시작', () => {
    expect(getLiveControls(BASE)).toBe('start');
    expect(getLiveControls(input({ isCounting: true }))).toBe('counting');
  });

  it('녹화 중·일시정지에는 일시정지·발표 끝내기·다시 찍기', () => {
    expect(getLiveControls(input({ recorderState: 'recording' }))).toBe('recording');
    expect(getLiveControls(input({ recorderState: 'paused' }))).toBe('recording');
  });

  it('발표를 끝내면 바로 올리지 않고 이대로 올리기·다시 찍기를 고름 (마무리·올리는 중에도 같은 줄)', () => {
    expect(getLiveControls(input({ recorderState: 'stopped', isFinishing: true }))).toBe('review');
    expect(getLiveControls(input({ recorderState: 'stopped', hasTake: true }))).toBe('review');
    expect(
      getLiveControls(input({ recorderState: 'stopped', hasTake: true, isSending: true })),
    ).toBe('review');
  });

  it('올리기가 끊기면 녹화본 다시 올리기 — 다시 올리는 중에는 진행률을 보이는 줄로', () => {
    const failed = input({ recorderState: 'stopped', hasTake: true, uploadFailed: true });
    expect(getLiveControls(failed)).toBe('retry');
    expect(getLiveControls({ ...failed, isSending: true })).toBe('review');
  });

  it('분석 시작만 다시 하면 되면 분석 다시 시작', () => {
    expect(
      getLiveControls(input({ recorderState: 'stopped', hasTake: true, canRestart: true })),
    ).toBe('restart');
  });

  it('녹화를 마무리하지 못했으면 다시 찍기만 (다른 오류보다 먼저)', () => {
    expect(
      getLiveControls(input({ recorderState: 'stopped', finishFailed: true, canRestart: true })),
    ).toBe('failed');
  });

  it('다 올려서 분석을 시작했으면 다시 찍기만', () => {
    expect(getLiveControls(input({ recorderState: 'stopped' }))).toBe('done');
  });
});

describe('shouldConfirmRetake', () => {
  it('녹화 중·끝낸 뒤 확인·올리기 실패 뒤에는 버릴 녹화가 있어서 한 번 물음', () => {
    expect(shouldConfirmRetake('recording')).toBe(true);
    expect(shouldConfirmRetake('review')).toBe(true);
    expect(shouldConfirmRetake('retry')).toBe(true);
  });

  it('마무리 실패·다 올린 뒤에는 버릴 것이 없어서 바로 새로 찍음', () => {
    expect(shouldConfirmRetake('failed')).toBe(false);
    expect(shouldConfirmRetake('done')).toBe(false);
  });
});

describe('isTakeAtRisk', () => {
  it('녹화 중·일시정지면 물음', () => {
    expect(isTakeAtRisk(input({ recorderState: 'recording' }))).toBe(true);
    expect(isTakeAtRisk(input({ recorderState: 'paused' }))).toBe(true);
  });

  it('시작 전·세는 중에는 묻지 않음', () => {
    expect(isTakeAtRisk(BASE)).toBe(false);
    expect(isTakeAtRisk(input({ isCounting: true }))).toBe(false);
  });

  it('끝낸 녹화본을 아직 올리지 않았으면 물음 (마무리 중·올리기 실패 포함)', () => {
    expect(isTakeAtRisk(input({ recorderState: 'stopped', isFinishing: true }))).toBe(true);
    expect(isTakeAtRisk(input({ recorderState: 'stopped', hasTake: true }))).toBe(true);
    expect(
      isTakeAtRisk(input({ recorderState: 'stopped', hasTake: true, uploadFailed: true })),
    ).toBe(true);
  });

  it('올리는 중이거나 다 올렸으면 묻지 않음', () => {
    expect(isTakeAtRisk(input({ recorderState: 'stopped', hasTake: true, isSending: true }))).toBe(
      false,
    );
    expect(isTakeAtRisk(input({ recorderState: 'stopped' }))).toBe(false);
  });
});

describe('shouldWarnBeforeUnload', () => {
  it('녹화 중·일시정지면 물음', () => {
    expect(shouldWarnBeforeUnload(input({ recorderState: 'recording' }))).toBe(true);
    expect(shouldWarnBeforeUnload(input({ recorderState: 'paused' }))).toBe(true);
  });

  it('시작 전·세는 중에는 묻지 않음', () => {
    expect(shouldWarnBeforeUnload(BASE)).toBe(false);
    expect(shouldWarnBeforeUnload(input({ isCounting: true }))).toBe(false);
  });

  it('올리는 중에도 녹화본을 들고 있으면 물음 (앱 안 이동은 묻지 않음)', () => {
    const sending = input({ recorderState: 'stopped', hasTake: true, isSending: true });
    expect(shouldWarnBeforeUnload(sending)).toBe(true);
    expect(isTakeAtRisk(sending)).toBe(false);
  });

  it('마무리 중·올리기 실패·분석 다시 시작 대기에도 물음', () => {
    expect(shouldWarnBeforeUnload(input({ recorderState: 'stopped', isFinishing: true }))).toBe(
      true,
    );
    expect(
      shouldWarnBeforeUnload(
        input({ recorderState: 'stopped', hasTake: true, uploadFailed: true }),
      ),
    ).toBe(true);
    expect(
      shouldWarnBeforeUnload(input({ recorderState: 'stopped', hasTake: true, canRestart: true })),
    ).toBe(true);
  });

  it('서버가 저장을 확인해 녹화본을 놓았으면 묻지 않음', () => {
    expect(shouldWarnBeforeUnload(input({ recorderState: 'stopped' }))).toBe(false);
    expect(shouldWarnBeforeUnload(input({ recorderState: 'stopped', finishFailed: true }))).toBe(
      false,
    );
  });
});

describe('isCountingDown', () => {
  it('장치가 준비돼 있으면 카운트다운을 센다', () => {
    expect(isCountingDown(true, 'ready', 'idle')).toBe(true);
  });

  it('카운트다운 중 장치가 끊기면 세기를 멈춘다 (녹화를 시작하지 않음)', () => {
    expect(isCountingDown(true, 'unavailable', 'idle')).toBe(false);
  });

  it('시작 버튼을 누르지 않았으면 세지 않는다', () => {
    expect(isCountingDown(false, 'ready', 'idle')).toBe(false);
  });
});
