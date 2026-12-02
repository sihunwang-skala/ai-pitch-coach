// src/lib/audio/micDevices.ts — 질의응답 마이크 고르기 · 소리 크기 재기 (마이크 확인 창과 실제 연습 녹음이 같이 씀)
// 창에서 고른 마이크(deviceId)를 연습 녹음까지 넘겨야 고른 마이크로 연습함 (12/2 시훈 님 요청)

// 질의응답 답변 녹음 설정. 확인 창도 같은 설정으로 열어야 소리 막대가 실제로 보낼 소리와 같음
// 답변 녹음이라 잡음 제거·울림 제거를 켬 (발표 녹화와 다름)
const QA_MIC_BASE: MediaTrackConstraints = {
  channelCount: 1,
  echoCancellation: true,
  noiseSuppression: true,
  autoGainControl: true,
};

export interface MicDevice {
  deviceId: string;
  label: string; // 화면에 보여 줄 이름
}

// deviceId를 주면 그 마이크만 씀 (없으면 브라우저 기본 마이크)
export function getQaMicConstraints(deviceId?: string): MediaStreamConstraints {
  if (deviceId === undefined || deviceId === '') return { audio: { ...QA_MIC_BASE } };
  return { audio: { ...QA_MIC_BASE, deviceId: { exact: deviceId } } };
}

// 고른 마이크가 빠져서 열 수 없을 때 나는 오류인지
function isMissingDevice(error: unknown): boolean {
  return (
    error instanceof Error &&
    (error.name === 'OverconstrainedError' || error.name === 'NotFoundError')
  );
}

// 마이크를 엶. 고른 마이크가 빠졌으면 기본 마이크로 다시 엶
export async function requestQaMic(
  mediaDevices: Pick<MediaDevices, 'getUserMedia'>,
  deviceId?: string,
): Promise<MediaStream> {
  try {
    return await mediaDevices.getUserMedia(getQaMicConstraints(deviceId));
  } catch (error) {
    if (deviceId === undefined || deviceId === '' || !isMissingDevice(error)) throw error;
    return mediaDevices.getUserMedia(getQaMicConstraints());
  }
}

// 마이크 목록. 권한을 받기 전에는 이름(label)이 비어 있어서 권한을 받은 뒤에 부름
export async function listMicDevices(
  mediaDevices: Pick<MediaDevices, 'enumerateDevices'>,
): Promise<MicDevice[]> {
  const devices = await mediaDevices.enumerateDevices();
  return devices
    .filter((device) => device.kind === 'audioinput' && device.deviceId !== '')
    .map((device, index) => ({
      deviceId: device.deviceId,
      label: device.label === '' ? `마이크 ${index + 1}` : device.label,
    }));
}

// 고른 마이크가 목록에 아직 있는지 — 빠졌으면 기본 마이크로 돌아감
export function keepChosenMic(chosen: string, devices: MicDevice[]): string {
  return devices.some((device) => device.deviceId === chosen) ? chosen : '';
}

// 고른 마이크를 기억해 두는 곳 (다음에 들어와도 같은 마이크). 저장소를 못 쓰면 기억하지 않음
const STORAGE_KEY = 'qa.micDeviceId';

export function loadChosenMic(): string {
  try {
    return window.localStorage.getItem(STORAGE_KEY) ?? '';
  } catch {
    return '';
  }
}

export function saveChosenMic(deviceId: string): void {
  try {
    if (deviceId === '') window.localStorage.removeItem(STORAGE_KEY);
    else window.localStorage.setItem(STORAGE_KEY, deviceId);
  } catch {
    // 기억하지 못해도 이번 연습에는 고른 마이크를 씀
  }
}

const LEVEL_GAIN = 4; // 말소리가 막대의 절반쯤 차도록 키우는 배수

// 소리 조각(-1~1)의 RMS를 0~1 막대 길이로 바꿈
export function toMicLevel(samples: Float32Array): number {
  if (samples.length === 0) return 0;
  let sum = 0;
  for (const sample of samples) sum += sample * sample;
  return Math.min(1, Math.sqrt(sum / samples.length) * LEVEL_GAIN);
}

// 확인 창이 열려 있는 동안 잡아 두는 마이크
export interface MicProbe {
  label: string | null; // 지금 잡은 마이크 이름 (모르면 null)
  deviceId: string | null; // 지금 잡은 마이크 (모르면 null)
  readLevel: () => number; // 지금 소리 크기 0~1 (소리를 재지 않으면 늘 0)
  close: () => void; // 소리 재기를 멈추고 마이크를 끔 — 연습 녹음이 마이크를 잡기 전에 꼭 부름
}

// 마이크를 열고, context를 주면 소리 크기를 잴 준비를 함 (context는 close가 닫음)
export async function openMicProbe(
  mediaDevices: Pick<MediaDevices, 'getUserMedia'>,
  deviceId: string | undefined,
  context: AudioContext | null,
): Promise<MicProbe> {
  let stream: MediaStream;
  try {
    stream = await requestQaMic(mediaDevices, deviceId);
  } catch (error) {
    void context?.close().catch(() => undefined);
    throw error;
  }
  const track = stream.getAudioTracks()[0];
  const label = track?.label ? track.label : null;
  const opened = track?.getSettings().deviceId ?? null;

  let readLevel = () => 0;
  let disconnect = () => {};
  if (context !== null) {
    try {
      const source = context.createMediaStreamSource(stream);
      const analyser = context.createAnalyser();
      source.connect(analyser); // 스피커로는 내보내지 않음 (내 소리가 다시 들리지 않게)
      const samples = new Float32Array(analyser.fftSize);
      readLevel = () => {
        analyser.getFloatTimeDomainData(samples);
        return toMicLevel(samples);
      };
      disconnect = () => source.disconnect();
    } catch (error) {
      // 소리 재기를 준비하다 실패하면 이미 연 마이크와 context를 끄고 알림 (#208 지원 님)
      stream.getTracks().forEach((item) => item.stop());
      void context.close().catch(() => undefined);
      throw error;
    }
  }

  let isClosed = false;
  return {
    label,
    deviceId: opened,
    readLevel: () => (isClosed ? 0 : readLevel()),
    close: () => {
      if (isClosed) return;
      isClosed = true;
      disconnect();
      stream.getTracks().forEach((item) => item.stop());
      void context?.close().catch(() => undefined);
    },
  };
}
