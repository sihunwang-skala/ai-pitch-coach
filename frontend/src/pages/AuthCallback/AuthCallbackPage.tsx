// pages/AuthCallback/AuthCallbackPage.tsx — 간편 로그인(구글·카카오·네이버)에서 돌아오는 주소 /auth/callback
// 서버가 쿠키를 심고 여기로 보내면, 누가 로그인했는지 물어보고(GET /api/auth/me) 내 제안으로 감
// 물어보기가 실패하면 로그인 화면에 실패 문구를 띄움
import { useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router';
import { getMe } from '@/api/auth';
import { Loading } from '@/components';
import { saveServerSession } from '@/lib/session';
import { paths } from '@/paths';
import type { SocialProvider } from '@/types/api';

const PROVIDERS: SocialProvider[] = ['google', 'kakao', 'naver'];

// 가짜 데이터일 때만 주소에 ?mock=google 처럼 어느 서비스인지 붙어 옴
function toProvider(value: string | null): SocialProvider | undefined {
  return PROVIDERS.find((provider) => provider === value);
}

export function AuthCallbackPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const mockProvider = toProvider(searchParams.get('mock'));

  useEffect(() => {
    let cancelled = false;
    getMe(mockProvider)
      .then((user) => {
        if (cancelled) return;
        if (!saveServerSession(user)) throw new Error('저장소를 쓸 수 없음');
        navigate(paths.proposals(), { replace: true });
      })
      .catch(() => {
        if (cancelled) return;
        navigate(paths.loginWithSocialError(), { replace: true });
      });
    return () => {
      cancelled = true;
    };
  }, [mockProvider, navigate]);

  return <Loading />;
}
