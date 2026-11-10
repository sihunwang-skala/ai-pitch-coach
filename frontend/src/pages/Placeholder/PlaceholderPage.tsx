// pages/Placeholder/PlaceholderPage.tsx — 아직 만들지 않은 화면 자리에 넣는 임시 화면
import styles from './PlaceholderPage.module.css';

interface PlaceholderPageProps {
  name: string;
}

export function PlaceholderPage({ name }: PlaceholderPageProps) {
  return (
    <div className={styles.page}>
      <h1 className={styles.title}>{name}</h1>
      <p className={styles.text}>준비 중이에요</p>
    </div>
  );
}
