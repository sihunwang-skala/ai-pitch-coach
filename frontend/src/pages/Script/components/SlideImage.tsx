// pages/Script/components/SlideImage.tsx — 장표 한 장의 그림. 그림이 없거나 못 불러오면 children(제목)을 대신 보여 줌
// 그림 주소는 서버가 스크립트를 줄 때마다 새로 만들고 1시간쯤 뒤 만료됨 → 못 불러오면 onLoadError로 알려 스크립트를 다시 받게 함
import { useState, type ReactNode } from 'react';
import styles from './cards.module.css';

interface SlideImageProps {
  imageUrl: string | null; // 아직 안 만들었거나 만들지 못했으면 null
  alt: string;
  onLoadError: () => void;
  children: ReactNode; // 그림 대신 보여 줄 것
}

export function SlideImage({ imageUrl, alt, onLoadError, children }: SlideImageProps) {
  // 불러오다 실패한 주소. 같은 주소로는 다시 시도하지 않고, 새 주소를 받으면 다시 그림을 보여 줌
  const [failedUrl, setFailedUrl] = useState<string | null>(null);

  if (imageUrl === null || imageUrl === failedUrl) return <>{children}</>;

  return (
    <img
      className={styles.slideImage}
      src={imageUrl}
      alt={alt}
      loading="lazy"
      draggable={false}
      onError={() => {
        setFailedUrl(imageUrl);
        onLoadError();
      }}
    />
  );
}
