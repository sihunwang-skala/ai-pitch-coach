// src/lib/audio/micCapture.ts — 마이크 소리를 작은 덩어리(약 43ms)로 메인 스레드에 넘김 (AudioWorklet)
// 엔진 화면의 audio-capture.js(CueCapture)와 같은 방식: 덩어리마다 AudioContext의 샘플 시계(startFrame)를 같이 넘김
// 소리를 스피커로 내보내지는 않음 (마이크 소리가 다시 들리지 않게 음량 0으로 연결)

// 오디오 스레드에서 도는 코드. 파일을 따로 두면 빌드가 옮겨 주지 않아서 글로 넣고 Blob 주소로 읽음
// 나중에 nginx에 CSP를 넣으면 script-src에 blob:을 열어야 함 (AudioWorklet 모듈은 script-src를 따름, #168 승민 님)
const PROCESSOR_NAME = 'pcm-capture';
const PROCESSOR_CODE = `
class PcmCapture extends AudioWorkletProcessor {
  constructor() { super(); this.buffer = new Float32Array(2048); this.used = 0; this.start = 0; }
  flush() {
    if (!this.used) return;
    const samples = this.buffer.slice(0, this.used);
    this.port.postMessage({ samples, startFrame: this.start }, [samples.buffer]);
    this.used = 0;
  }
  process(inputs) {
    const channels = inputs[0];
    if (!channels || !channels.length) return true;
    for (let i = 0; i < channels[0].length; i++) {
      if (!this.used) this.start = currentFrame + i;
      let sample = 0;
      for (const channel of channels) sample += channel[i] || 0;
      this.buffer[this.used++] = sample / channels.length;
      if (this.used === this.buffer.length) this.flush();
    }
    return true;
  }
}
registerProcessor('${PROCESSOR_NAME}', PcmCapture);
`;

// 같은 AudioContext에 두 번 읽으면 이름이 겹쳐 오류가 나서, 읽은 것을 기억함
const loaded = new WeakMap<BaseAudioContext, Promise<void>>();

function loadProcessor(context: BaseAudioContext): Promise<void> {
  let loading = loaded.get(context);
  if (loading === undefined) {
    const url = URL.createObjectURL(new Blob([PROCESSOR_CODE], { type: 'application/javascript' }));
    loading = context.audioWorklet.addModule(url).finally(() => URL.revokeObjectURL(url));
    loaded.set(context, loading);
  }
  return loading;
}

// samples: 모노 -1~1 (context.sampleRate Hz), startFrame: 첫 샘플의 AudioContext 샘플 시계
export type MicBlockListener = (samples: Float32Array, startFrame: number) => void;

// stream의 소리를 잡기 시작함. 돌려준 함수를 부르면 멈춤 (stream의 장치는 끄지 않음 — 켠 쪽이 끔)
export async function startMicCapture(
  context: AudioContext,
  stream: MediaStream,
  onBlock: MicBlockListener,
): Promise<() => void> {
  await loadProcessor(context);
  const source = context.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(context, PROCESSOR_NAME);
  const mute = context.createGain();
  mute.gain.value = 0;
  node.port.onmessage = (event: MessageEvent<{ samples: Float32Array; startFrame: number }>) => {
    onBlock(event.data.samples, event.data.startFrame);
  };
  source.connect(node).connect(mute).connect(context.destination);
  return () => {
    node.port.onmessage = null;
    source.disconnect();
    node.disconnect();
    mute.disconnect();
  };
}
