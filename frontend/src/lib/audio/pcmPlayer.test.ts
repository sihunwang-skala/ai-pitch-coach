import { describe, expect, it } from 'vitest';
import { PcmPlayer, REST_POSE } from './pcmPlayer';

describe('PcmPlayer.readSpeechPose', () => {
  it('ㅁ과 무음에서 입을 닫고 ㅗ에서 오므리며 ㅣ에서 양옆으로 벌린다', () => {
    const sampleRate = 48000;
    let level = 0.14;
    let peaks: [number, number][] = [];
    const analyser = {
      fftSize: 1024,
      get frequencyBinCount() {
        return this.fftSize / 2;
      },
      connect() {},
      getFloatTimeDomainData(wave: Float32Array) {
        wave.fill(level);
      },
      getFloatFrequencyData(spectrum: Float32Array) {
        spectrum.fill(-110);
        for (const [hz, db] of peaks) spectrum[Math.round((hz * this.fftSize) / sampleRate)] = db;
      },
    };
    const player = new PcmPlayer(
      {
        state: 'running',
        currentTime: 0.1,
        sampleRate,
        createAnalyser: () => analyser,
        createBuffer: () => ({ duration: 1, getChannelData: () => new Float32Array(1) }),
        createBufferSource: () => ({ connect() {}, start() {}, stop() {} }),
      } as unknown as AudioContext,
      24000,
    );
    player.enqueue(new ArrayBuffer(2));

    // 음량이 같은 ㅁ과 모음에서 중·고음의 차이를 확인한다.
    peaks = [
      [250, -24],
      [800, -55],
      [2400, -75],
    ];
    expect(player.readSpeechPose().open).toBeLessThan(0.05);
    peaks = [
      [470, -25],
      [560, -30],
      [1120, -38],
    ];
    expect(player.readSpeechPose().round).toBeGreaterThan(0.85);
    peaks = [
      [330, -24],
      [2650, -43],
    ];
    expect(player.readSpeechPose().wide).toBeGreaterThan(0.85);

    level = 0;
    expect(player.readSpeechPose()).toEqual(REST_POSE);
    level = 0.14;
    player.stop();
    expect(player.readSpeechPose()).toEqual(REST_POSE);
  });
});
