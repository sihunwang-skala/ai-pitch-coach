// pages/Script/components/SlideList.tsx — 왼쪽 '장표' 카드 (피그마 nav.card.slides)
// 장마다 번호와 작은 장표. 지금 쓰는 장은 초록 테두리. 많으면 카드 안에서만 스크롤
// 작은 장표에는 서버가 만든 그림을 넣고, 그림이 없으면(만드는 중·못 만듦) 제목을 넣음
import type { ScriptSlide } from '@/types/api';
import { getSlideHeading } from '../scriptSlides';
import styles from './cards.module.css';
import { SlideImage } from './SlideImage';

interface SlideListProps {
  slides: ScriptSlide[];
  currentNo: number; // 지금 쓰는 장
  disabled: boolean; // AI가 고치는 중이면 다른 장으로 못 가게 막음
  onSelect: (slideNo: number) => void;
  onImageError: () => void; // 그림을 못 불러옴 (주소 만료 등)
}

export function SlideList({ slides, currentNo, disabled, onSelect, onImageError }: SlideListProps) {
  return (
    <nav className={`${styles.card} ${styles.slides}`} aria-label="장표">
      <header className={styles.head}>
        <h2 className={styles.title}>장표</h2>
        <span className={styles.sub}>{slides.length}장</span>
      </header>

      {/* 카드 높이는 가운데 카드에 맞추고, 목록은 그 안에서 스크롤 */}
      <div className={styles.thumbsWrap}>
        <ol className={styles.thumbs}>
          {slides.map((slide) => {
            const isCurrent = slide.slideNo === currentNo;
            return (
              <li key={slide.slideNo}>
                <button
                  type="button"
                  className={`${styles.thumb} ${isCurrent ? styles.current : ''}`}
                  aria-current={isCurrent ? 'true' : undefined}
                  disabled={disabled}
                  onClick={() => onSelect(slide.slideNo)}
                >
                  <span className={styles.thumbNo}>{slide.slideNo}</span>
                  <span className={styles.thumbPage}>
                    <SlideImage
                      imageUrl={slide.imageUrl}
                      alt={getSlideHeading(slide)}
                      onLoadError={onImageError}
                    >
                      <span className={styles.thumbTitle}>{slide.title}</span>
                    </SlideImage>
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      </div>
    </nav>
  );
}
