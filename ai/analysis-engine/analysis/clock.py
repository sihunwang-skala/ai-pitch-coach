"""시각 표기: 한국 시간 + "+09:00" (팀 요청 11/16, 구현기록 58).

서버가 컨테이너(UTC)에서 돌면 datetime.now()가 UTC인데 끝에 시간대 표시가 없어 받는 쪽이 구분할 수 없었다.
새로 찍는 시각은 now()로, 예전에 저장된 시간대 없는 값은 kst()로 읽을 때 바꾼다
(시간대 없는 값 = 그 값을 찍은 서버의 시스템 시간대로 본다: 로컬 노트북은 KST, 컨테이너는 UTC).
"""
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9), "KST")


def now() -> str:
    """지금 한국 시간. 예: 2026-11-09T14:07:12+09:00"""
    return datetime.now(KST).isoformat(timespec="seconds")


def kst(s):
    """ISO 문자열을 한국 시간 + "+09:00"으로. 비었거나 못 읽으면 그대로 돌려준다."""
    if not s or not isinstance(s, str):
        return s
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return s
    if dt.tzinfo is None:
        dt = dt.astimezone()  # 시스템 시간대로 보고 시간대를 붙인다
    return dt.astimezone(KST).isoformat(timespec="seconds")
