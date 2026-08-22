import { describe, expect, it } from "vitest";
import { calculateSaju } from "./engine";
import { generateFreeInsights } from "./insights";

function calc() {
  return calculateSaju({
    gender: "MALE",
    calendarType: "SOLAR",
    isLeapMonth: false,
    birthDate: "2005-12-23",
    birthTime: "08:37",
    isTimeUnknown: false,
    birthCountry: "KR",
    birthRegion: null,
  });
}

describe("generateFreeInsights", () => {
  it("키워드를 3~5개 반환한다", () => {
    const insights = generateFreeInsights(calc(), new Date("2026-06-01"));
    expect(insights.keywords.length).toBeGreaterThanOrEqual(3);
    expect(insights.keywords.length).toBeLessThanOrEqual(5);
    expect(new Set(insights.keywords).size).toBe(insights.keywords.length);
  });

  it("연도별 세운(年柱)과 코멘트를 포함한다", () => {
    const insights = generateFreeInsights(calc(), new Date("2026-06-01"));
    expect(insights.yearFortune.year).toBe(2026);
    expect(insights.yearFortune.yearGanZhi).toMatch(/^[가-힣]{2}$/);
    expect(insights.yearFortune.comment.length).toBeGreaterThan(0);
  });

  it("성향/오행 코멘트가 빈 문자열이 아니다", () => {
    const insights = generateFreeInsights(calc(), new Date("2026-06-01"));
    expect(insights.personality.length).toBeGreaterThan(0);
    expect(insights.ohaengComment.length).toBeGreaterThan(0);
  });
});
