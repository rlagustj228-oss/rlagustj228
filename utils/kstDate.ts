// 한국 표준시(KST, UTC+9, 서머타임 없음) 기준 날짜 경계 계산.
// 관리자 대시보드의 "오늘" 집계 등, 사용자 입력을 다루지 않는 순수 시간 계산 유틸.
const KST_OFFSET_MS = 9 * 60 * 60 * 1000;

/** 지금 이 순간이 속한 KST 날짜의 00:00을 나타내는 Date(UTC 인스턴트)를 반환한다. */
export function startOfTodayKst(reference: Date = new Date()): Date {
  const kstNow = new Date(reference.getTime() + KST_OFFSET_MS);
  const y = kstNow.getUTCFullYear();
  const m = kstNow.getUTCMonth();
  const d = kstNow.getUTCDate();
  return new Date(Date.UTC(y, m, d, 0, 0, 0) - KST_OFFSET_MS);
}

export function endOfTodayKst(reference: Date = new Date()): Date {
  const start = startOfTodayKst(reference);
  return new Date(start.getTime() + 24 * 60 * 60 * 1000);
}
