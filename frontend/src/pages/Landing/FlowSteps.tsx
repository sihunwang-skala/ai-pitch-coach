// pages/Landing/FlowSteps.tsx — 랜딩 '이용 흐름' 다섯 단계 (팀 시안 v4 구조, 회차 비교는 리포트에 묶음)
// 넓은 화면: 왼쪽 단계 글을 내리면 화면 가운데에 가장 가까운 단계가 켜지고, 오른쪽 멈춘 창에서 그 단계 녹화가 처음부터 재생
// 창 아래 가는 선은 영상 진행, 왼쪽 세로선은 읽은 만큼 차오름
// 좁은 화면(900px 이하): 단계마다 영상이 글 아래에 붙고, 보일 때만 재생
import { useEffect, useRef, useState } from 'react';
import { CLIPS, type Clip, playQuietly, prefersReducedMotion, scrollRootOf } from './motion';
import styles from './FlowSteps.module.css';

interface Step {
  label: string;
  title: string;
  text: string;
  chips: string[];
  clip: Clip;
}

const STEPS: Step[] = [
  {
    label: '자료 올리기',
    title: 'RFP, 제안서, 발표 자료를 올려요',
    text: '올린 자료로 핵심 키워드를 정리해요. 직접 적고 Enter를 누르면 목록에 바로 들어가요.',
    chips: ['PDF · PPTX · DOCX', '핵심 키워드 정리'],
    clip: CLIPS.documents,
  },
  {
    label: '발표 스크립트',
    title: '장표마다 스크립트를 다듬어요',
    text: '장표를 골라 말할 내용을 고치고, 막히는 곳은 AI 코치에게 바로 물어봐요.',
    chips: ['장표별 스크립트', 'AI 코치'],
    clip: CLIPS.script,
  },
  {
    label: '발표 리허설',
    title: '실전처럼 녹화하며 연습해요',
    text: '5초를 센 뒤 녹화가 시작되고, 말 빠르기 같은 지표가 발표하는 동안 바로 바뀌어요. 끝내면 바로 분석을 시작해요.',
    chips: ['실시간 지표', '찍어 둔 영상도 올릴 수 있어요'],
    clip: CLIPS.live,
  },
  {
    label: '질의응답 연습',
    title: 'AI 평가위원이 묻고, 꼬리질문으로 파고들어요',
    text: '평가위원이 목소리로 묻고, 답이 부족하면 같은 위원이 더 자세히 · 근거 · 검증을 이어서 물어요. 받을 것 같은 질문을 미리 적어 두면 그 질문도 꺼내요.',
    chips: ['실시간 음성', '꼬리질문', '내가 추가한 질문'],
    clip: CLIPS.qa,
  },
  {
    label: '발표 리포트',
    title: '고칠 것만 콕 집어 줘요',
    text: '이번 회차에서 고칠 세 가지부터 장별 말 빠르기, 질의응답 평가, 회차 비교까지 리포트 한 곳에서 탭으로 확인해요.',
    chips: ['고칠 것 3가지', '질의응답 리포트', '회차 비교'],
    clip: CLIPS.report,
  },
];

interface Props {
  paused: boolean; // 영상 멈추기 버튼을 눌렀는지
}

export function FlowSteps({ paused }: Props) {
  const rootRef = useRef<HTMLDivElement>(null);
  const stepRefs = useRef<(HTMLLIElement | null)[]>([]);
  const videoRefs = useRef<(HTMLVideoElement | null)[]>([]);
  const railRef = useRef<HTMLElement>(null);
  const progressRef = useRef<HTMLElement>(null);
  const [current, setCurrent] = useState(0);
  const [visible, setVisible] = useState(false);
  const shownStepRef = useRef(-1); // 지금 창에 처음부터 틀어 둔 단계
  // 오른쪽 창이 보이는 넓은 화면인지 (900px 이하에서는 창이 숨어서 처음 두 영상도 미리 안 받음)
  const [wideViewer] = useState(
    () => !(window.matchMedia?.('(max-width: 900px)').matches ?? false),
  );

  // 화면 가운데에 가장 가까운 단계 고르기 + 세로선 채우기
  useEffect(() => {
    const root = rootRef.current;
    const scroller = scrollRootOf(root);
    if (!root || !scroller) return;
    let frame = 0;
    const update = () => {
      frame = 0;
      const middle = window.innerHeight / 2;
      let best = 0;
      let bestDistance = Infinity;
      stepRefs.current.forEach((step, index) => {
        if (!step) return;
        const box = step.getBoundingClientRect();
        const distance = Math.abs((box.top + box.bottom) / 2 - middle);
        if (distance < bestDistance) {
          bestDistance = distance;
          best = index;
        }
      });
      setCurrent(best);
      const list = root.querySelector('ol')?.getBoundingClientRect();
      if (list && railRef.current) {
        const filled = Math.max(0, Math.min(1, (middle - list.top) / list.height));
        railRef.current.style.height = `${filled * 100}%`;
      }
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(update);
    };
    onScroll();
    scroller.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll);
    return () => {
      cancelAnimationFrame(frame);
      scroller.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onScroll);
    };
  }, []);

  // 오른쪽 창이 보이는지
  useEffect(() => {
    const viewer = rootRef.current?.querySelector(`.${styles.viewer}`);
    if (!viewer) return;
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), {
      threshold: 0.05,
    });
    observer.observe(viewer);
    return () => observer.disconnect();
  }, []);

  // 켜진 단계 영상만 재생, 나머지는 멈춤. 단계가 바뀌면 처음부터
  // 창이 화면 밖이거나 움직임 줄이기 설정이면 켜진 영상도 멈추고 진행선도 갱신하지 않음
  useEffect(() => {
    const active = videoRefs.current[current];
    videoRefs.current.forEach((video, index) => {
      if (video && index !== current) video.pause();
    });
    if (!active) return;
    const showProgress = () => {
      if (progressRef.current && active.duration) {
        progressRef.current.style.width = `${(active.currentTime / active.duration) * 100}%`;
      }
    };
    if (shownStepRef.current !== current) {
      shownStepRef.current = current;
      active.currentTime = 0;
      showProgress();
    }
    if (!visible || paused || prefersReducedMotion()) {
      active.pause();
      return;
    }
    // 창이 보일 때만 이 단계와 다음 단계 영상을 미리 받음 (좁은 화면에서는 창이 숨어 있어 안 받음)
    active.preload = 'auto';
    const next = videoRefs.current[current + 1];
    if (next) next.preload = 'auto';
    playQuietly(active);
    let frame = requestAnimationFrame(function tick() {
      showProgress();
      frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [current, visible, paused]);

  // 좁은 화면: 글 아래 영상은 보일 때 불러와서 재생 (멈추기 버튼을 누르면 멈춤)
  useEffect(() => {
    const inline = [
      ...(rootRef.current?.querySelectorAll<HTMLVideoElement>(`.${styles.inlineVideo}`) ?? []),
    ];
    const observer = new IntersectionObserver(
      (entries) =>
        entries.forEach(({ target, isIntersecting }) => {
          const video = target as HTMLVideoElement;
          if (getComputedStyle(video).display === 'none') return;
          if (!isIntersecting || paused) return video.pause();
          if (!video.src) video.src = video.dataset.src ?? '';
          if (!prefersReducedMotion()) playQuietly(video);
        }),
      { threshold: 0.3 },
    );
    inline.forEach((video) => observer.observe(video));
    return () => observer.disconnect();
  }, [paused]);

  return (
    <div ref={rootRef} className={styles.grid}>
      <div className={styles.steps}>
        <span className={styles.rail} aria-hidden="true">
          <b ref={railRef} />
        </span>
        <ol className={styles.list}>
          {STEPS.map((step, index) => (
            <li
              key={step.label}
              ref={(element) => {
                stepRefs.current[index] = element;
              }}
              className={`${styles.step} ${index === current ? styles.active : ''}`}
            >
              <span className={styles.number}>
                {String(index + 1).padStart(2, '0')} · {step.label}
              </span>
              <h3 className={styles.title}>{step.title}</h3>
              <p className={styles.text}>{step.text}</p>
              <ul className={styles.chips}>
                {step.chips.map((chip) => (
                  <li key={chip} className={chip === '꼬리질문' ? styles.chipKey : undefined}>
                    {chip}
                  </li>
                ))}
              </ul>
              <div className={styles.inlineFrame}>
                <video
                  className={styles.inlineVideo}
                  data-src={step.clip.video}
                  poster={step.clip.poster}
                  muted
                  loop
                  playsInline
                  preload="none"
                  aria-label={`${step.label} 실제 화면`}
                />
              </div>
            </li>
          ))}
        </ol>
      </div>

      <div className={styles.viewer}>
        <div className={styles.frame}>
          <div className={styles.bar} aria-hidden="true">
            <i />
            <i />
            <i />
          </div>
          <div className={styles.screens}>
            {STEPS.map((step, index) => (
              <video
                key={step.label}
                ref={(element) => {
                  videoRefs.current[index] = element;
                }}
                className={`${styles.screen} ${index === current ? styles.screenOn : ''}`}
                src={step.clip.video}
                poster={step.clip.poster}
                muted
                playsInline
                preload={wideViewer && index < 2 ? 'auto' : 'none'}
                aria-label={`${step.label} 실제 화면`}
                aria-hidden={index !== current}
                onEnded={(event) => {
                  // 켜진 단계이고, 창이 보이고, 움직임 줄이기가 아닐 때만 처음부터 다시
                  if (index !== current || !visible || paused || prefersReducedMotion()) return;
                  event.currentTarget.currentTime = 0;
                  playQuietly(event.currentTarget);
                }}
              />
            ))}
          </div>
          <div className={styles.progress} aria-hidden="true">
            <b ref={progressRef} />
          </div>
        </div>
        <div className={styles.caption}>
          <span>
            <strong>{STEPS[current].label}</strong> 실제 화면
          </span>
          <span className={styles.dots} aria-hidden="true">
            {STEPS.map((step, index) => (
              <i key={step.label} className={index === current ? styles.dotOn : undefined} />
            ))}
          </span>
        </div>
      </div>
    </div>
  );
}
