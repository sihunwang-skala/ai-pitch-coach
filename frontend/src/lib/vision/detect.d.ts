// 자동 복사본 — 원본: ai/analysis-engine/web/js/vision/detect.d.ts
// 직접 고치지 말 것. 원본을 고친 뒤 ai/analysis-engine/tools/sync_vision_to_frontend.sh를 돌린다.
// vision/detect.js의 타입. 엔진은 쓰지 않고, 팀 React 앱(TypeScript)이 복사본을 import할 때 쓴다(고도화 22번).
// 프레임 칸의 뜻과 엔진에서 쓰는 지표는 docs/React_감지_연결안_1129.md 3절. 좌표는 화면 대비 0~1.

/** 장면 하나(0.1초마다)의 감지 결과. 올린 모델의 칸만 채워진다. */
export interface VisionFrame {
  /** 녹화 시작 기준 초(소수 2자리) */
  t: number;
  /** 얼굴이 보였나 / 머리+눈동자 방향(도) / 입꼬리 평균 / 표정 계수 6개 */
  face?: boolean;
  yaw?: number;
  pitch?: number;
  smile?: number;
  fc?: Record<string, number>;
  /** 얼굴을 코 주변을 잘라 다시 찾았으면 "crop" / 화면의 얼굴 수(2 이상일 때만) */
  faceSrc?: 'crop';
  faces?: number;
  /** 양어깨가 보였나 / 화면 속 사람 수 */
  pose?: boolean;
  people?: number;
  /** 코·왼어깨·오른어깨·왼손목·오른손목 [x, y] */
  nose?: [number, number];
  ls?: [number, number];
  rs?: [number, number];
  lw?: [number, number];
  rw?: [number, number];
  lwVis?: number;
  rwVis?: number;
  /** 몸 손짓 종류(raise·spread·extend 또는 null), 판정 가능, 확신 */
  g?: string | null;
  gObs?: boolean;
  gQ?: number;
  /** 손 모양 종류(open_palm·pointing_up), 판정 가능, 종류별 점수 */
  hk?: string[];
  hObs?: boolean;
  hs?: Record<string, number>;
  /** 맥락 판정용: 엉덩이 중심 높이(화면 y, 엉덩이 둘 다 보일 때만) */
  hy?: number;
  /** 몸 방향(°, 3D 어깨 앞뒤 차이). 카메라 정면 0 */
  tw?: number;
  /** 손마다 [손목 x, 손목 y, 쥔 정도, 코에 가장 가까운 손끝 x, y]. 손 모델을 돌린 장면에만 */
  hd?: [number, number, number, number, number][];
  /** 화면에 점을 그릴 때만 쓰는 값. 서버로 보내지 않는다 */
  _landmarks?: unknown;
  /** 연구 모드 원자료. 서버로 보내지 않는다 */
  _raw?: unknown;
}

export interface InitOptions {
  /** 손 모양 인식까지 돌릴지(기본 true) */
  hands?: boolean;
  /**
   * 자세 모델 크기(기본 lite).
   * 팀 앱(프론트 이미지, fetch-mediapipe.sh)은 pose_landmarker_lite·face_landmarker·gesture_recognizer만 받아 둔다 →
   * 앱에서는 'lite'만 쓴다. 'full'·'heavy'는 엔진 개발 화면용이라 앱에서 고르면 모델 파일이 없어 404 (PR #110 리뷰 4)
   */
  pose?: 'lite' | 'full' | 'heavy';
  /** 모델 하나만 올림(영상 파일을 모델마다 따로 훑을 때) */
  only?: 'face' | 'pose' | 'hand' | null;
  /** 모델·wasm 주소. 앱은 '/mediapipe/' */
  base?: string | null;
}

/** 같은 시각의 상반신 결과(따로 훑을 때 얼굴·손 찾기에 씀) */
export interface FrameHint {
  pose?: boolean;
  nose?: [number, number];
  ls?: [number, number];
  rs?: [number, number];
  lw?: [number, number];
  rw?: [number, number];
}

export class MotionDetector {
  /** 올린 모델과 GPU/CPU, 예: ["Face GPU", "Pose lite GPU"] */
  models: string[];
  /** 마지막 장면 처리 시간(ms) */
  ms: number;
  init(onStatus?: (status: string) => void, options?: InitOptions): Promise<void>;
  /** 앞 장면을 처리 중이면 null */
  detect(
    video: HTMLVideoElement,
    t: number,
    hint?: FrameHint | null,
    research?: boolean,
  ): Promise<VisionFrame | null>;
  close(): void;
}
