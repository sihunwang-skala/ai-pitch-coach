// 마이크 음성을 AudioContext 샘플 시계와 함께 메인 스레드로 넘긴다 (실시간 자막용).
// 출처: gesture-script-demo(Cue)의 public/audio-capture.js 그대로.
// Transfer mono PCM blocks with the AudioContext's absolute sample frame clock.
class CueCapture extends AudioWorkletProcessor {
 constructor(){super();this.buffer=new Float32Array(2048);this.used=0;this.start=0;this.port.onmessage=({data})=>{if(data==='flush'){this.flush();this.port.postMessage({type:'flushed'});}};}
 flush(){if(!this.used)return;const samples=this.buffer.slice(0,this.used);this.port.postMessage({type:'audio',samples,startFrame:this.start},[samples.buffer]);this.used=0;}
 process(inputs){const channels=inputs[0];if(!channels?.length)return true;
  for(let i=0;i<channels[0].length;i++){if(!this.used)this.start=currentFrame+i;let sample=0;for(const channel of channels)sample+=channel[i]||0;this.buffer[this.used++]=sample/channels.length;if(this.used===this.buffer.length)this.flush();}
  return true; // Output stays silent: no microphone playback.
 }
}
registerProcessor('cue-capture',CueCapture);
