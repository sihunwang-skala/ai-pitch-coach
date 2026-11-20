// pages/DeviceCheck/DeviceCheckPage.tsx — 발표 리허설 시작 전 장치 확인 (피그마 v4 '시작 전 장치 확인')
import { useEffect, useRef } from 'react';
import { useNavigate, useParams } from 'react-router';
import { PageHero } from '@/components';
import { NotFoundPage } from '@/pages/NotFound/NotFoundPage';
import { paths } from '@/paths';
import { useDocumentsQuery } from '@/queries/documents';
import { useProposalQuery } from '@/queries/proposals';
import { parseId } from '@/utils/params';
import { useDeviceCheck, type DeviceStatus } from './useDeviceCheck';
import styles from './DeviceCheckPage.module.css';

type ChipTone = 'good' | 'bad' | 'neutral';

const DEVICE_CHIP: Record<DeviceStatus, { tone: ChipTone; text: string }> = {
  checking: { tone: 'neutral', text: '확인 중' },
  ready: { tone: 'good', text: '연결됨' },
  denied: { tone: 'bad', text: '권한 필요' },
  unavailable: { tone: 'bad', text: '찾을 수 없음' },
};

interface CheckRowProps {
  title: string;
  text: string;
  tone: ChipTone;
  chip: string;
}

function CheckRow({ title, text, tone, chip }: CheckRowProps) {
  return (
    <li className={styles.check}>
      <div className={styles.checkBody}>
        <p className={styles.checkTitle}>{title}</p>
        <p className={styles.checkText}>{text}</p>
      </div>
      <span className={`${styles.chip} ${styles[tone]}`}>{chip}</span>
    </li>
  );
}

export function DeviceCheckPage() {
  const params = useParams();
  const proposalId = parseId(params.proposalId);
  if (proposalId === null) return <NotFoundPage />;
  return <DeviceCheck proposalId={proposalId} />;
}

function DeviceCheck({ proposalId }: { proposalId: number }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const { status, stream, cameraLabel, micLabel, micLevel, retry } = useDeviceCheck();
  const { data: documents } = useDocumentsQuery(proposalId);
  const { data: proposal } = useProposalQuery(proposalId);
  const limitMinutes = proposal?.presentationMinutes ?? null; // 제안에 넣어 둔 발표 시간(분)
  const navigate = useNavigate();

  // 카메라 영상을 <video>에 연결 (srcObject는 속성으로 못 넣어서 여기서 넣음)
  useEffect(() => {
    if (videoRef.current !== null) videoRef.current.srcObject = stream;
  }, [stream]);

  const slides = documents?.find((document) => document.type === 'SLIDES');
  const device = DEVICE_CHIP[status];
  const canStart = status === 'ready';

  function handleStart() {
    // 실시간 발표 화면이 5초를 센 뒤 녹화를 시작하도록 표시를 같이 넘김
    navigate(paths.rehearsalLive(proposalId), { state: { autoStart: true } });
  }

  function handleSwitchToUpload() {
    navigate(paths.rehearsalUpload(proposalId));
  }

  // TODO: 제목 위 제안 이름 칩 (제안 홈과 같은 것)

  return (
    <PageHero title="발표 리허설" subtitle="시작하기 전에 카메라와 마이크를 확인해요.">
      {status === 'denied' || status === 'unavailable' ? (
        <section className={styles.card}>
          <span className={`${styles.chip} ${styles.bad}`}>{device.text}</span>
          <h2 className={styles.cardTitle}>카메라와 마이크를 쓸 수 없어요</h2>
          <p className={styles.notice}>
            {status === 'denied'
              ? '브라우저 주소창 왼쪽의 자물쇠 아이콘에서 카메라와 마이크를 ‘허용’으로 바꾼 뒤 다시 확인해 주세요.'
              : '카메라나 마이크를 찾지 못했어요. 연결을 확인한 뒤 다시 확인해 주세요.'}
          </p>
          <div className={styles.actions}>
            <button type="button" className={styles.primary} onClick={retry}>
              다시 확인
            </button>
            <button type="button" className={styles.outline} onClick={handleSwitchToUpload}>
              영상 올리기로 바꾸기
            </button>
          </div>
        </section>
      ) : (
        <section className={styles.card}>
          <h2 className={styles.cardTitle}>카메라와 마이크 확인</h2>

          <div className={styles.row}>
            <div className={styles.preview}>
              <video ref={videoRef} className={styles.video} autoPlay muted playsInline />
              <span className={styles.previewLabel}>내 카메라 미리 보기</span>
            </div>

            <div className={styles.checksBox}>
              <ul className={styles.checks}>
                <CheckRow
                  title="카메라"
                  text={cameraLabel ?? '카메라를 확인하고 있어요'}
                  tone={device.tone}
                  chip={device.text}
                />
                <CheckRow
                  title="마이크"
                  text={micLabel ?? '마이크를 확인하고 있어요'}
                  tone={device.tone}
                  chip={device.text}
                />
                <CheckRow
                  title="발표 자료"
                  text={
                    slides === undefined
                      ? '아직 올린 발표 자료가 없어요'
                      : slides.pageCount === null
                        ? slides.fileName
                        : `${slides.fileName} · ${slides.pageCount}장`
                  }
                  tone={slides === undefined ? 'neutral' : 'good'}
                  chip={slides === undefined ? '없음' : '준비됨'}
                />
                <CheckRow
                  title="제한 시간"
                  text="넘으면 화면에 알려 드려요"
                  tone={limitMinutes === null ? 'neutral' : 'good'}
                  chip={limitMinutes === null ? '–' : `${limitMinutes}분`}
                />
              </ul>

              <div className={styles.micLevel}>
                <span className={styles.checkText}>마이크 소리 크기</span>
                <span className={styles.meter} aria-hidden="true">
                  <span className={styles.meterFill} style={{ width: `${micLevel * 100}%` }} />
                </span>
              </div>
            </div>
          </div>

          <div className={styles.actions}>
            <button
              type="button"
              className={styles.primary}
              disabled={!canStart}
              onClick={handleStart}
            >
              발표 시작
            </button>
            <button type="button" className={styles.outline} onClick={handleSwitchToUpload}>
              영상 올리기로 바꾸기
            </button>
            <p className={styles.hint}>시작을 누르면 5초 뒤에 녹화가 시작돼요</p>
          </div>
        </section>
      )}
    </PageHero>
  );
}
