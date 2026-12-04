// 장치를 꽂거나 뺐을 때 켤 마이크 — 장치 확인은 기본 마이크로 돌아가고, 녹화 화면은 켜 둔 마이크를 바꾸지 않음 (#414 지원 님 리뷰)
import { describe, expect, it } from 'vitest';
import { micAfterDeviceChange } from './useDeviceCheck';

const BUILT_IN = { deviceId: 'built-in', label: 'MacBook 마이크' };
const USB = { deviceId: 'usb', label: 'USB 마이크' };

describe('장치를 꽂거나 뺐을 때 켤 마이크', () => {
  it('장치 확인: 고른 마이크가 빠지면 기본 마이크로 돌아간다', () => {
    expect(micAfterDeviceChange('usb', [BUILT_IN], true)).toBe('');
  });

  it('장치 확인: 고른 마이크가 그대로 있으면 바꾸지 않는다', () => {
    expect(micAfterDeviceChange('usb', [BUILT_IN, USB], true)).toBe('usb');
  });

  it('녹화 화면: 고른 마이크가 빠져도 켜 둔 장치를 바꾸지 않는다 (녹화 중인 트랙을 끄지 않게)', () => {
    expect(micAfterDeviceChange('usb', [BUILT_IN], false)).toBe('usb');
  });
});
