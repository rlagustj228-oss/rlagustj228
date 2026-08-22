import { describe, expect, it } from "vitest";
import { zodTextFormat } from "openai/helpers/zod";
import { calculateSaju } from "@/lib/saju/engine";
import { buildSajuPaidReportPrompt } from "./prompt";
import { sajuPaidReportSchema } from "./schema";

function calc() {
  return calculateSaju({
    gender: "FEMALE",
    calendarType: "SOLAR",
    isLeapMonth: false,
    birthDate: "1990-05-20",
    birthTime: "14:15",
    isTimeUnknown: false,
    birthCountry: "KR",
    birthRegion: "서울",
  });
}

describe("buildSajuPaidReportPrompt", () => {
  it("계산된 간지/오행/십신 데이터를 포함한다", () => {
    const { input } = buildSajuPaidReportPrompt(calc(), { years: [2026, 2027] });
    const result = calc();
    expect(input).toContain(result.pillars.year.ganZhi);
    expect(input).toContain(result.pillars.day.ganZhi);
    expect(input).toContain("2026년");
    expect(input).toContain("2027년");
  });

  it("이름/생년월일/출생지역 등 원본 개인정보를 포함하지 않는다", () => {
    const { instructions, input } = buildSajuPaidReportPrompt(calc(), { years: [2026] });
    const combined = instructions + input;
    expect(combined).not.toContain("1990-05-20");
    expect(combined).not.toContain("서울");
    expect(combined).not.toContain("14:15");
  });

  it("AI가 계산을 다시 하지 않도록 지시사항에 명시한다", () => {
    const { instructions } = buildSajuPaidReportPrompt(calc(), { years: [2026] });
    expect(instructions).toMatch(/다시 계산|추측하지 않/);
  });

  it("시간을 모르면 시주가 없다고 명시한다", () => {
    const noTime = calculateSaju({
      gender: "MALE",
      calendarType: "SOLAR",
      isLeapMonth: false,
      birthDate: "1990-05-20",
      birthTime: null,
      isTimeUnknown: true,
      birthCountry: "KR",
      birthRegion: null,
    });
    const { input } = buildSajuPaidReportPrompt(noTime, { years: [2026] });
    expect(input).toContain("계산하지 않음");
  });
});

describe("sajuPaidReportSchema", () => {
  it("OpenAI structured output(zodTextFormat)으로 정상 변환된다", () => {
    // 네트워크 호출 없이, zod 스키마가 strict JSON Schema로 변환 가능한지만 검증한다.
    // (지원하지 않는 zod 기능을 쓰면 이 시점에 예외가 발생한다.)
    expect(() => zodTextFormat(sajuPaidReportSchema, "saju_paid_report")).not.toThrow();
  });
});
