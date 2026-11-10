// components/Loading/Loading.tsx — 처음 불러오는 중(isPending)에 보여 주는 표시
import spinnerUrl from '@/assets/spinner.svg';
import styles from './Loading.module.css';

interface LoadingProps {
  label?: string;
}

export function Loading({ label = '불러오고 있어요' }: LoadingProps) {
  return (
    <div className={styles.loading} role="status">
      <img className={styles.spinner} src={spinnerUrl} width={28} height={27.6854} alt="" />
      <span className={styles.label}>{label}</span>
    </div>
  );
}
