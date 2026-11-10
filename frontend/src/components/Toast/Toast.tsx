// components/Toast/Toast.tsx — 화면 아래에 잠깐 뜨는 안내 (언제 띄우고 지울지는 쓰는 쪽에서 정함)
import styles from './Toast.module.css';

interface ToastProps {
  message: string;
}

export function Toast({ message }: ToastProps) {
  return (
    <div className={styles.toast} role="status">
      {message}
    </div>
  );
}
