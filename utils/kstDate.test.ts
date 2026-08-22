import { describe, expect, it } from "vitest";
import { endOfTodayKst, startOfTodayKst } from "./kstDate";

describe("startOfTodayKst", () => {
  it("KST 자정 이후 시각은 같은 KST 날짜의 00:00(UTC 인스턴트)을 반환한다", () => {
    // 2026-08-22 15:30 UTC = 2026-08-23 00:30 KST
    const reference = new Date("2026-08-22T15:30:00.000Z");
    const start = startOfTodayKst(reference);
    // 2026-08-23 00:00 KST = 2026-08-22 15:00 UTC
    expect(start.toISOString()).toBe("2026-08-22T15:00:00.000Z");
  });

  it("KST 자정 직전 시각은 전날 KST 00:00을 반환한다", () => {
    // 2026-08-22 14:59 UTC = 2026-08-22 23:59 KST
    const reference = new Date("2026-08-22T14:59:00.000Z");
    const start = startOfTodayKst(reference);
    // 2026-08-22 00:00 KST = 2026-08-21 15:00 UTC
    expect(start.toISOString()).toBe("2026-08-21T15:00:00.000Z");
  });
});

describe("endOfTodayKst", () => {
  it("startOfTodayKst보다 정확히 24시간 뒤다", () => {
    const reference = new Date("2026-08-22T15:30:00.000Z");
    const start = startOfTodayKst(reference);
    const end = endOfTodayKst(reference);
    expect(end.getTime() - start.getTime()).toBe(24 * 60 * 60 * 1000);
  });
});
