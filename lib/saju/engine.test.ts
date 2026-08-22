import { describe, expect, it } from "vitest";
import { calculateSaju, SajuInputError } from "./engine";
import type { SajuInput } from "@/types/saju";

// 이 테스트의 기대값(년/월/일/시주 간지, 절기 경계 등)은 사주 계산 엔진이 내부적으로
// 사용하는 lunar-javascript 패키지 자체의 테스트 스위트(__tests__/EightChar.test.js,
// __tests__/Lunar.test.js)에서 그대로 가져온 것이다. 우리 엔진 코드가 새로 만든 값이
// 아니라, 이미 검증된 라이브러리 값과 우리 엔진의 출력이 일치하는지 확인하는 회귀 테스트다.

function baseInput(overrides: Partial<SajuInput>): SajuInput {
  return {
    gender: "MALE",
    calendarType: "SOLAR",
    isLeapMonth: false,
    birthDate: "2000-01-01",
    birthTime: "12:00",
    isTimeUnknown: false,
    birthCountry: "KR",
    birthRegion: null,
    ...overrides,
  };
}

describe("calculateSaju - 기본 사주 계산", () => {
  it("양력 2005-12-23 08:37 -> 을유/무자/신사/임진 (EightChar.test.js test1)", () => {
    const result = calculateSaju(
      baseInput({ birthDate: "2005-12-23", birthTime: "08:37" }),
    );
    expect(result.pillars.year.ganZhi).toBe("을유");
    expect(result.pillars.month.ganZhi).toBe("무자");
    expect(result.pillars.day.ganZhi).toBe("신사");
    expect(result.pillars.time?.ganZhi).toBe("임진");
  });

  it("입춘 이전 생일은 전년도 년주를 사용한다 (1988-02-02, 입춘 이전)", () => {
    // EightChar.test.js test4: 1988-02-02 22:30 -> 정묘/계축/정해/신해
    // 1988년 입춘은 2/4~2/5경이므로, 2/2는 입춘 이전 -> 년주가 1987년(丁卯) 기준이어야 한다.
    const result = calculateSaju(
      baseInput({ birthDate: "1988-02-02", birthTime: "22:30" }),
    );
    expect(result.pillars.year.ganZhi).toBe("정묘");
    expect(result.pillars.month.ganZhi).toBe("계축");
    expect(result.pillars.day.ganZhi).toBe("정해");
    expect(result.pillars.time?.ganZhi).toBe("신해");
  });
});

describe("calculateSaju - 자시(子時) 경계 처리", () => {
  // 이 프로젝트는 23:00부터 익일 일주를 적용하는 조자시 기준을 채택했다.
  // docs/SAJU_RULES.md 참고. lunar-javascript EightChar.test.js의 test2/test2a/test3과
  // 동일한 날짜(1988-02-15)로 검증한다.

  it("22:30(자시 이전)에는 당일 일주를 사용한다", () => {
    const result = calculateSaju(
      baseInput({ birthDate: "1988-02-15", birthTime: "22:30" }),
    );
    expect(result.pillars.day.ganZhi).toBe("경자");
  });

  it("23:30(자시 이후)에는 익일 일주를 사용한다 (조자시 기준)", () => {
    const result = calculateSaju(
      baseInput({ birthDate: "1988-02-15", birthTime: "23:30" }),
    );
    expect(result.pillars.day.ganZhi).toBe("신축");
  });

  it("daySect 메타데이터가 1(조자시 기준)로 기록된다", () => {
    const result = calculateSaju(baseInput({}));
    expect(result.meta.daySect).toBe(1);
  });
});

describe("calculateSaju - 음력/윤달 입력", () => {
  it("2025년 윤6월 1일(음력) -> 양력 2025-07-25로 변환된다 (Lunar.test.js test061)", () => {
    const result = calculateSaju(
      baseInput({
        calendarType: "LUNAR",
        isLeapMonth: true,
        birthDate: "2025-06-01",
        isTimeUnknown: true,
        birthTime: null,
      }),
    );
    expect(result.resolvedSolar).toMatchObject({ year: 2025, month: 7, day: 25 });
  });

  it("같은 날짜라도 평달(윤달 아님)이면 다른 양력 날짜로 변환된다 (Lunar.test.js test062)", () => {
    const result = calculateSaju(
      baseInput({
        calendarType: "LUNAR",
        isLeapMonth: false,
        birthDate: "2025-06-01",
        isTimeUnknown: true,
        birthTime: null,
      }),
    );
    expect(result.resolvedSolar).toMatchObject({ year: 2025, month: 6, day: 25 });
  });
});

describe("calculateSaju - 출생시간 모름", () => {
  it("시주가 null이고, 정오를 가정했다는 메타데이터가 기록된다", () => {
    const result = calculateSaju(
      baseInput({ isTimeUnknown: true, birthTime: null, birthDate: "2005-12-23" }),
    );
    expect(result.pillars.time).toBeNull();
    expect(result.meta.isTimeUnknown).toBe(true);
    expect(result.meta.assumedNoonForUnknownTime).toBe(true);
    expect(result.resolvedSolar.hour).toBe(12);
  });

  it("시간을 모르면 오행 분포는 6개(년+월+일)만 집계된다", () => {
    const result = calculateSaju(
      baseInput({ isTimeUnknown: true, birthTime: null, birthDate: "2005-12-23" }),
    );
    const total = Object.values(result.ohaengDistribution).reduce((a, b) => a + b, 0);
    expect(total).toBe(6);
  });

  it("시간을 알면 오행 분포는 8개(년+월+일+시)가 집계된다", () => {
    const result = calculateSaju(
      baseInput({ birthDate: "2005-12-23", birthTime: "08:37" }),
    );
    const total = Object.values(result.ohaengDistribution).reduce((a, b) => a + b, 0);
    expect(total).toBe(8);
  });
});

describe("calculateSaju - 일간/오행/십신 파생값", () => {
  it("일간은 일주 천간과 동일하고, 오행이 함께 계산된다", () => {
    const result = calculateSaju(
      baseInput({ birthDate: "2005-12-23", birthTime: "08:37" }),
    );
    // 일주 = 신사(辛巳) -> 일간 = 신(辛) -> 오행 금
    expect(result.dayMaster.gan).toBe("신");
    expect(result.dayMaster.ohaeng).toBe("금");
  });

  it("일간 자신의 십신은 '일간'으로 표기된다", () => {
    const result = calculateSaju(baseInput({}));
    expect(result.pillars.day.ganSipsin).toBe("일간");
  });

  it("engineVersion이 결과에 포함된다", () => {
    const result = calculateSaju(baseInput({}));
    expect(result.engineVersion).toMatch(/^\d{4}\.\d+$/);
  });
});

describe("calculateSaju - 입력 검증", () => {
  it("잘못된 날짜 형식이면 SajuInputError를 던진다", () => {
    expect(() => calculateSaju(baseInput({ birthDate: "2005/12/23" }))).toThrow(
      SajuInputError,
    );
  });

  it("잘못된 시간 형식이면 SajuInputError를 던진다", () => {
    expect(() => calculateSaju(baseInput({ birthTime: "25:99" }))).toThrow(
      SajuInputError,
    );
  });
});
