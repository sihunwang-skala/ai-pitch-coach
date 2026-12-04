// src/lib/session.test.ts — 로그인 상태 읽기·로그인·로그아웃·401 처리·계정 바뀔 때 조회 결과 비우기
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { AuthUser } from '@/types/api';

const STORAGE_KEY = 'captainq.session';
const USER_A: AuthUser = {
  userId: 1,
  name: '사용자1',
  email: 'user1@captainq.dev',
  provider: 'EMAIL',
};
const USER_B: AuthUser = {
  userId: 7,
  name: '새 사용자',
  email: 'new@captainq.dev',
  provider: 'EMAIL',
};

// 브라우저 저장소 대신 (테스트는 브라우저 없이 돔)
function memoryStorage() {
  const map = new Map<string, string>();
  return {
    getItem: (key: string) => map.get(key) ?? null,
    setItem: (key: string, value: string) => void map.set(key, value),
    removeItem: (key: string) => void map.delete(key),
  };
}

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const UNAUTHORIZED = { code: 'UNAUTHORIZED', message: '로그인이 필요해요' };

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => {
    resolve = done;
  });
  return { promise, resolve };
}

let storage: ReturnType<typeof memoryStorage>;
let fetchMock: ReturnType<typeof vi.fn>;
let storageListeners: ((event: StorageEvent) => void)[];

// 다른 탭에서 저장소를 바꿨을 때 브라우저가 이 탭에 보내는 storage 이벤트 흉내
function otherTabWrites(newValue: string | null) {
  const oldValue = storage.getItem(STORAGE_KEY);
  if (newValue === null) storage.removeItem(STORAGE_KEY);
  else storage.setItem(STORAGE_KEY, newValue);
  const event = { key: STORAGE_KEY, oldValue, newValue } as StorageEvent;
  storageListeners.forEach((listener) => listener(event));
}

// 모듈 맨 위에서 VITE_USE_MOCK을 읽어서, 환경을 바꾼 뒤 새로 불러옴
async function load(useMock = false) {
  vi.stubEnv('VITE_USE_MOCK', useMock ? 'true' : 'false');
  vi.resetModules();
  const session = await import('./session');
  const { queryClient } = await import('./queryClient');
  const { api } = await import('@/api/client');
  return { ...session, queryClient, api };
}

function storeUser(user: AuthUser) {
  storage.setItem(STORAGE_KEY, JSON.stringify({ kind: 'server', user }));
}

beforeEach(() => {
  storage = memoryStorage();
  storageListeners = [];
  vi.stubGlobal('window', {
    localStorage: storage,
    addEventListener: (type: string, listener: (event: StorageEvent) => void) => {
      if (type === 'storage') storageListeners.push(listener);
    },
    removeEventListener: () => {},
  });
  fetchMock = vi.fn();
  vi.stubGlobal('fetch', fetchMock);
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe('parseSession', () => {
  it('비어 있으면 로그인 안 한 것', async () => {
    const { parseSession } = await load();
    expect(parseSession(null)).toBeNull();
    expect(parseSession('')).toBeNull();
  });

  it('예전 형식(이메일만, kind: mock)은 서버 쿠키가 없어서 로그인 안 한 것으로 본다', async () => {
    const { parseSession } = await load();
    expect(parseSession('user1@captainq.dev')).toBeNull();
    expect(parseSession('{"kind":"mock","email":"user1@captainq.dev"}')).toBeNull();
  });

  it('서버 로그인은 사용자 정보까지 읽는다', async () => {
    const { parseSession } = await load();
    const user: AuthUser = {
      userId: 7,
      name: '구글 사용자',
      email: 'g@captainq.dev',
      provider: 'GOOGLE',
    };
    expect(parseSession(JSON.stringify({ kind: 'server', user }))).toEqual({
      kind: 'server',
      user,
    });
  });

  it('모양이 깨졌으면 로그인 안 한 것으로 본다', async () => {
    const { parseSession } = await load();
    expect(parseSession('{"kind":"server","user":{"name":"x"}}')).toBeNull();
    expect(parseSession('{not json')).toBeNull();
  });
});

describe('signIn', () => {
  it('계정 5개 이메일도 서버에 로그인하고(POST /api/auth/login) 받은 사용자를 저장한다', async () => {
    const { signIn, parseSession, getSessionRaw } = await load();
    fetchMock.mockResolvedValue(jsonResponse(200, USER_A));

    await expect(signIn(' user1@captainq.dev ', 'captainq1!')).resolves.toBe('ok');

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe('/api/auth/login');
    expect(init.method).toBe('POST');
    expect(JSON.parse(init.body as string)).toEqual({
      email: 'user1@captainq.dev',
      password: 'captainq1!',
    });
    expect(parseSession(getSessionRaw())).toEqual({ kind: 'server', user: USER_A });
  });

  it('비밀번호가 틀리면(401) wrong, 로그인은 저장하지 않는다', async () => {
    const { signIn, getSessionRaw } = await load();
    fetchMock.mockResolvedValue(
      jsonResponse(401, { code: 'INVALID_CREDENTIALS', message: '맞지 않아요' }),
    );
    await expect(signIn('user1@captainq.dev', 'x')).resolves.toBe('wrong');
    expect(getSessionRaw()).toBeNull();
  });

  it('가짜 데이터 모드에서만 계정 5개를 서버 없이 대조한다', async () => {
    const { signIn, parseSession, getSessionRaw } = await load(true);
    await expect(signIn('user1@captainq.dev', 'captainq1!')).resolves.toBe('ok');
    await expect(signIn('user1@captainq.dev', 'wrong')).resolves.toBe('wrong');
    expect(fetchMock).not.toHaveBeenCalled();
    expect(parseSession(getSessionRaw())?.user.email).toBe('user1@captainq.dev');
  });
});

describe('signOut', () => {
  it('서버가 로그아웃(204)하면 로그인과 조회 결과를 지운다', async () => {
    const { signOut, getSessionRaw, queryClient } = await load();
    storeUser(USER_A);
    queryClient.setQueryData(['proposals'], ['A의 제안']);
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    await expect(signOut()).resolves.toBe('ok');
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/auth/logout');
    expect(getSessionRaw()).toBeNull();
    expect(queryClient.getQueryData(['proposals'])).toBeUndefined();
  });

  it('이미 로그인이 끝났으면(401) 로그아웃된 것으로 보고 지운다', async () => {
    const { signOut, getSessionRaw } = await load();
    storeUser(USER_A);
    fetchMock.mockResolvedValue(jsonResponse(401, UNAUTHORIZED));
    await expect(signOut()).resolves.toBe('ok');
    expect(getSessionRaw()).toBeNull();
  });

  it('서버 오류(500)면 로그인을 그대로 두고 failed', async () => {
    const { signOut, getSessionRaw, queryClient } = await load();
    storeUser(USER_A);
    queryClient.setQueryData(['proposals'], ['A의 제안']);
    fetchMock.mockResolvedValue(jsonResponse(500, { code: 'INTERNAL', message: '오류' }));

    await expect(signOut()).resolves.toBe('failed');
    expect(getSessionRaw()).not.toBeNull();
    expect(queryClient.getQueryData(['proposals'])).toEqual(['A의 제안']);
  });

  it('통신이 끊기면 로그인을 그대로 두고 failed → 다시 누르면 로그아웃된다', async () => {
    const { signOut, getSessionRaw } = await load();
    storeUser(USER_A);
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'));
    await expect(signOut()).resolves.toBe('failed');
    expect(getSessionRaw()).not.toBeNull();

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(signOut()).resolves.toBe('ok');
    expect(getSessionRaw()).toBeNull();
  });
});

describe('로그인이 필요한 요청의 401', () => {
  it('로그인과 조회 결과를 지운다', async () => {
    const { api, getSessionRaw, queryClient } = await load();
    storeUser(USER_A);
    queryClient.setQueryData(['proposals'], ['A의 제안']);
    fetchMock.mockResolvedValue(jsonResponse(401, UNAUTHORIZED));

    await expect(api('/api/proposals')).rejects.toMatchObject({ status: 401 });
    expect(getSessionRaw()).toBeNull();
    expect(queryClient.getQueryData(['proposals'])).toBeUndefined();
  });

  it('/api/auth/*의 401은 로그인을 지우지 않는다', async () => {
    const { api, getSessionRaw } = await load();
    storeUser(USER_A);
    fetchMock.mockResolvedValue(jsonResponse(401, UNAUTHORIZED));
    await expect(api('/api/auth/login', { method: 'POST' })).rejects.toMatchObject({
      status: 401,
    });
    expect(getSessionRaw()).not.toBeNull();
  });

  it('요청 뒤 다른 계정으로 로그인했으면 늦게 온 이전 401은 무시한다', async () => {
    const { api, getSessionRaw, saveServerSession, parseSession } = await load();
    storeUser(USER_A);
    const late = deferred<Response>();
    fetchMock.mockReturnValue(late.promise);

    const request = api('/api/proposals');
    saveServerSession(USER_B);
    late.resolve(jsonResponse(401, UNAUTHORIZED));

    await expect(request).rejects.toMatchObject({ status: 401 });
    expect(parseSession(getSessionRaw())?.user.userId).toBe(USER_B.userId);
  });
});

describe('verifySession (앱을 열 때)', () => {
  it('서버 쿠키가 만료됐으면(me 401) 저장해 둔 로그인을 지운다', async () => {
    const { verifySession, getSessionRaw } = await load();
    storeUser(USER_A);
    fetchMock.mockResolvedValue(jsonResponse(401, UNAUTHORIZED));
    await verifySession();
    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/auth/me');
    expect(getSessionRaw()).toBeNull();
  });

  it('쿠키가 살아 있거나 서버가 안 되면 그대로 둔다', async () => {
    const { verifySession, getSessionRaw } = await load();
    storeUser(USER_A);
    fetchMock.mockResolvedValueOnce(jsonResponse(200, USER_A));
    await verifySession();
    expect(getSessionRaw()).not.toBeNull();

    fetchMock.mockResolvedValueOnce(jsonResponse(500, { code: 'INTERNAL', message: '오류' }));
    await verifySession();
    expect(getSessionRaw()).not.toBeNull();
  });

  it('쿠키의 주인이 다른 사용자면(로컬 A·서버 B) 캐시를 비우고 B로 맞춘다', async () => {
    const { verifySession, getSessionRaw, parseSession, queryClient } = await load();
    storeUser(USER_A);
    queryClient.setQueryData(['proposals'], ['A의 제안']);
    fetchMock.mockResolvedValue(jsonResponse(200, USER_B));

    await verifySession();
    expect(parseSession(getSessionRaw())?.user).toEqual(USER_B);
    expect(queryClient.getQueryData(['proposals'])).toBeUndefined();
  });

  it('같은 사용자면 캐시는 두고 이름 등만 최신으로 맞춘다', async () => {
    const { verifySession, getSessionRaw, parseSession, queryClient } = await load();
    storeUser(USER_A);
    queryClient.setQueryData(['proposals'], ['A의 제안']);
    fetchMock.mockResolvedValue(jsonResponse(200, { ...USER_A, name: '바뀐 이름' }));

    await verifySession();
    expect(parseSession(getSessionRaw())?.user.name).toBe('바뀐 이름');
    expect(queryClient.getQueryData(['proposals'])).toEqual(['A의 제안']);
  });

  it('기다리는 사이 새로 로그인했으면 늦게 온 /me 응답(200·401)이 덮지 않는다', async () => {
    const { verifySession, saveServerSession, getSessionRaw, parseSession } = await load();
    const other: AuthUser = { ...USER_B, userId: 9, email: 'other@captainq.dev' };

    storeUser(USER_A);
    const late200 = deferred<Response>();
    fetchMock.mockReturnValueOnce(late200.promise);
    const first = verifySession();
    saveServerSession(USER_B);
    late200.resolve(jsonResponse(200, other));
    await first;
    expect(parseSession(getSessionRaw())?.user).toEqual(USER_B);

    const late401 = deferred<Response>();
    fetchMock.mockReturnValueOnce(late401.promise);
    const second = verifySession();
    saveServerSession(USER_A);
    late401.resolve(jsonResponse(401, UNAUTHORIZED));
    await second;
    expect(parseSession(getSessionRaw())?.user).toEqual(USER_A);
  });

  it('저장해 둔 로그인이 없으면 묻지 않는다', async () => {
    const { verifySession } = await load();
    storage.setItem(STORAGE_KEY, 'user1@captainq.dev'); // 예전 형식
    await verifySession();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe('계정이 바뀔 때 조회 결과', () => {
  it('로그인하면 이전 사용자의 조회 결과를 비우고, 늦게 온 이전 응답도 넣지 않는다', async () => {
    const { saveServerSession, queryClient } = await load();
    queryClient.setQueryData(['proposal', 1], 'A의 제안 1');
    const late = deferred<string[]>();
    const pending = queryClient
      .fetchQuery({ queryKey: ['proposals'], queryFn: () => late.promise })
      .catch(() => 'cancelled');

    saveServerSession(USER_B);
    late.resolve(['A의 제안 제목']);
    await pending;

    expect(queryClient.getQueryData(['proposals'])).toBeUndefined();
    expect(queryClient.getQueryData(['proposal', 1])).toBeUndefined();
  });
});

describe('다른 탭에서 로그인 상태가 바뀔 때', () => {
  it('B로 바뀌면 이 탭의 A 조회 결과(진행 중 포함)를 비우고 새 사용자를 알린다', async () => {
    const { subscribeSession, getSessionRaw, parseSession, queryClient } = await load();
    storeUser(USER_A);
    queryClient.setQueryData(['proposals'], ['A의 제안']);
    const late = deferred<string[]>();
    const pending = queryClient
      .fetchQuery({ queryKey: ['proposal', 1], queryFn: () => late.promise })
      .catch(() => 'cancelled');
    const listener = vi.fn();
    subscribeSession(listener);

    otherTabWrites(JSON.stringify({ kind: 'server', user: USER_B }));
    late.resolve(['A의 제안 제목']);
    await pending;

    expect(listener).toHaveBeenCalled();
    expect(parseSession(getSessionRaw())?.user).toEqual(USER_B);
    expect(queryClient.getQueryData(['proposals'])).toBeUndefined();
    expect(queryClient.getQueryData(['proposal', 1])).toBeUndefined();
  });

  it('이전 계정의 늦은 저장 응답은 새 계정의 캐시와 분석 알림을 건드리지 않는다', async () => {
    const { queryClient: previous } = await load();
    const queryModule = await import('./queryClient');
    const watch = await import('./analysisWatch');
    storeUser(USER_A);
    watch.watchAnalysis(1, 5, 'RECORDING');
    const late = deferred<string>();
    const callback = late.promise.then((title) => previous.setQueryData(['proposal', 1], title));

    otherTabWrites(JSON.stringify({ kind: 'server', user: USER_B }));
    late.resolve('A의 제안');
    await callback;

    expect(queryModule.queryClient).not.toBe(previous);
    expect(queryModule.queryClient.getQueryData(['proposal', 1])).toBeUndefined();
    expect(watch.getWatchedAnalyses()).toEqual([]);
  });

  it('로그아웃(값이 사라짐)도 캐시를 비운다', async () => {
    const { queryClient } = await load();
    storeUser(USER_A);
    queryClient.setQueryData(['proposals'], ['A의 제안']);
    otherTabWrites(null);
    expect(queryClient.getQueryData(['proposals'])).toBeUndefined();
  });

  it('같은 사용자의 이름만 바뀌었거나 다른 키면 캐시를 둔다', async () => {
    const { queryClient, handleOtherTabChange } = await load();
    storeUser(USER_A);
    queryClient.setQueryData(['proposals'], ['A의 제안']);
    otherTabWrites(JSON.stringify({ kind: 'server', user: { ...USER_A, name: '바뀐 이름' } }));
    handleOtherTabChange({ key: 'other.key', oldValue: null, newValue: 'x' });
    expect(queryClient.getQueryData(['proposals'])).toEqual(['A의 제안']);
  });
});
