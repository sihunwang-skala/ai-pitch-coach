// lib/audio/micDevices.test.ts — 마이크 목록 · 고른 마이크 넘기기 · 정리(트랙 끄기)
import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  getQaMicConstraints,
  keepChosenMic,
  listMicDevices,
  loadChosenMic,
  openMicProbe,
  requestQaMic,
  saveChosenMic,
  toMicLevel,
} from './micDevices';

// 가짜 마이크 트랙: 껐는지 기록함
function fakeStream(label = 'USB 마이크', deviceId = 'usb') {
  const track = {
    label,
    stopped: false,
    stop() {
      this.stopped = true;
    },
    getSettings: () => ({ deviceId }),
  };
  const stream = {
    getAudioTracks: () => [track],
    getTracks: () => [track],
  } as unknown as MediaStream;
  return { stream, track };
}

function fakeMedia(stream: MediaStream) {
  const calls: MediaStreamConstraints[] = [];
  return {
    calls,
    getUserMedia: vi.fn(async (constraints: MediaStreamConstraints) => {
      calls.push(constraints);
      return stream;
    }),
  };
}

function device(kind: MediaDeviceKind, deviceId: string, label: string) {
  return { kind, deviceId, label, groupId: '', toJSON: () => ({}) } as MediaDeviceInfo;
}

describe('listMicDevices', () => {
  it('마이크(audioinput)만 고르고, 이름이 비면 번호로 부른다', async () => {
    const media = {
      enumerateDevices: async () => [
        device('audioinput', 'default', '기본값 - 내장 마이크'),
        device('videoinput', 'cam', '카메라'),
        device('audiooutput', 'spk', '스피커'),
        device('audioinput', 'usb', ''),
        device('audioinput', '', ''), // 권한 전에는 deviceId도 빔 → 뺌
      ],
    };
    expect(await listMicDevices(media)).toEqual([
      { deviceId: 'default', label: '기본값 - 내장 마이크' },
      { deviceId: 'usb', label: '마이크 2' },
    ]);
  });
});

describe('keepChosenMic', () => {
  const list = [{ deviceId: 'usb', label: 'USB 마이크' }];
  it('고른 마이크가 목록에 있으면 그대로', () => {
    expect(keepChosenMic('usb', list)).toBe('usb');
  });
  it('고른 마이크가 빠졌으면 기본(빈 값)으로', () => {
    expect(keepChosenMic('bluetooth', list)).toBe('');
  });
});

describe('getQaMicConstraints', () => {
  it('고른 마이크를 exact로 넘기고, 답변 녹음 설정(잡음·울림 제거)은 그대로', () => {
    expect(getQaMicConstraints('usb')).toEqual({
      audio: {
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        deviceId: { exact: 'usb' },
      },
    });
  });
  it('안 골랐으면 deviceId 없이 (브라우저 기본 마이크)', () => {
    expect(getQaMicConstraints('')).not.toHaveProperty('audio.deviceId');
    expect(getQaMicConstraints()).not.toHaveProperty('audio.deviceId');
  });
});

describe('requestQaMic (연습 녹음이 마이크를 여는 곳)', () => {
  it('고른 마이크로 연다', async () => {
    const { stream } = fakeStream();
    const media = fakeMedia(stream);
    await requestQaMic(media, 'usb');
    expect(media.calls).toEqual([getQaMicConstraints('usb')]);
  });

  it('고른 마이크가 빠졌으면(OverconstrainedError) 기본 마이크로 다시 연다', async () => {
    const { stream } = fakeStream();
    const missing = Object.assign(new Error('없음'), { name: 'OverconstrainedError' });
    const getUserMedia = vi.fn().mockRejectedValueOnce(missing).mockResolvedValueOnce(stream);
    expect(await requestQaMic({ getUserMedia }, 'usb')).toBe(stream);
    expect(getUserMedia.mock.calls.map((call) => call[0])).toEqual([
      getQaMicConstraints('usb'),
      getQaMicConstraints(),
    ]);
  });

  it('권한이 막힌 오류는 그대로 던진다 (다시 열지 않음)', async () => {
    const denied = Object.assign(new Error('막힘'), { name: 'NotAllowedError' });
    const getUserMedia = vi.fn().mockRejectedValue(denied);
    await expect(requestQaMic({ getUserMedia }, 'usb')).rejects.toBe(denied);
    expect(getUserMedia).toHaveBeenCalledTimes(1);
  });
});

describe('openMicProbe (확인 창이 잡아 두는 마이크)', () => {
  it('고른 마이크를 열고 이름·기기를 알려 준다', async () => {
    const { stream } = fakeStream('USB 마이크', 'usb');
    const media = fakeMedia(stream);
    const probe = await openMicProbe(media, 'usb', null);
    expect(media.calls[0]).toEqual(getQaMicConstraints('usb'));
    expect(probe.label).toBe('USB 마이크');
    expect(probe.deviceId).toBe('usb');
    expect(probe.readLevel()).toBe(0); // 소리를 재지 않으면 0
  });

  it('close를 부르면 트랙을 끄고 AudioContext를 닫는다 (두 번 불러도 한 번만)', async () => {
    const { stream, track } = fakeStream();
    const source = { connect: vi.fn(), disconnect: vi.fn() };
    const analyser = {
      fftSize: 4,
      getFloatTimeDomainData: (samples: Float32Array) => samples.fill(0.1),
    };
    const context = {
      createMediaStreamSource: vi.fn(() => source),
      createAnalyser: () => analyser,
      close: vi.fn(async () => undefined),
    } as unknown as AudioContext;
    const probe = await openMicProbe(fakeMedia(stream), undefined, context);
    expect(source.connect).toHaveBeenCalledWith(analyser);
    expect(probe.readLevel()).toBeCloseTo(0.4);

    probe.close();
    probe.close();
    expect(track.stopped).toBe(true);
    expect(source.disconnect).toHaveBeenCalledTimes(1);
    expect(context.close).toHaveBeenCalledTimes(1);
    expect(probe.readLevel()).toBe(0);
  });

  it('마이크를 못 열면 만들어 둔 AudioContext도 닫는다', async () => {
    const context = { close: vi.fn(async () => undefined) } as unknown as AudioContext;
    const getUserMedia = vi.fn().mockRejectedValue(new Error('막힘'));
    await expect(openMicProbe({ getUserMedia }, undefined, context)).rejects.toThrow();
    expect(context.close).toHaveBeenCalledTimes(1);
  });

  it('소리 재기를 준비하다 실패하면 연 마이크를 끄고 AudioContext도 닫는다', async () => {
    const { stream, track } = fakeStream();
    const context = {
      createMediaStreamSource: vi.fn(() => {
        throw new Error('연결 실패');
      }),
      close: vi.fn(async () => undefined),
    } as unknown as AudioContext;
    await expect(openMicProbe(fakeMedia(stream), undefined, context)).rejects.toThrow('연결 실패');
    expect(track.stopped).toBe(true);
    expect(context.close).toHaveBeenCalledTimes(1);
  });
});

describe('toMicLevel', () => {
  it('조용하면 0, 크면 1에서 멈춘다', () => {
    expect(toMicLevel(new Float32Array(8))).toBe(0);
    expect(toMicLevel(new Float32Array(8).fill(0.9))).toBe(1);
    expect(toMicLevel(new Float32Array(0))).toBe(0);
  });
});

describe('고른 마이크 기억하기', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('저장하고 다시 읽는다. 빈 값이면 지운다', () => {
    const store = new Map<string, string>();
    vi.stubGlobal('window', {
      localStorage: {
        getItem: (key: string) => store.get(key) ?? null,
        setItem: (key: string, value: string) => store.set(key, value),
        removeItem: (key: string) => store.delete(key),
      },
    });
    saveChosenMic('usb');
    expect(loadChosenMic()).toBe('usb');
    saveChosenMic('');
    expect(loadChosenMic()).toBe('');
  });

  it('저장소를 못 쓰면 오류 없이 기본으로', () => {
    vi.stubGlobal('window', {
      localStorage: {
        getItem: () => {
          throw new Error('막힘');
        },
        setItem: () => {
          throw new Error('막힘');
        },
      },
    });
    expect(() => saveChosenMic('usb')).not.toThrow();
    expect(loadChosenMic()).toBe('');
  });
});
