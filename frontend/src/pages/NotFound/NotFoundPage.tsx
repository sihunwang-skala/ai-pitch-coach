// pages/NotFound/NotFoundPage.tsx — 없는 주소로 들어왔을 때 보이는 화면
import { useNavigate } from 'react-router';
import { Button } from '@/components';
import { paths } from '@/paths';
import styles from './NotFoundPage.module.css';

export function NotFoundPage() {
  const navigate = useNavigate();

  return (
    <div className={styles.page}>
      <h1 className={styles.title}>페이지를 찾을 수 없어요</h1>
      <p className={styles.text}>주소가 바뀌었거나 없는 화면이에요.</p>
      <Button variant="primary" onClick={() => navigate(paths.proposals())}>
        내 제안으로 →
      </Button>
    </div>
  );
}
