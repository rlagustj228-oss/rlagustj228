import { Lunar, Solar } from "lunar-javascript";
import {
  JIJI_MAP,
  ganOhaeng,
  ganToHangul,
  sipsinToHangul,
  zhiOhaeng,
  zhiToHangul,
  type Ohaeng,
} from "./hanja";
import type {
  OhaengDistribution,
  Pillar,
  SajuCalculationResult,
  SajuInput,
} from "@/types/saju";

// docs/SAJU_RULES.md에서 확정한 계산 기준의 버전. 기준이 바뀌면 반드시 올린다.
export const SAJU_ENGINE_VERSION = "2026.1";

// 자시(23:00~00:59) 경계 처리 기준: 1 = 23시부터 익일 일주 적용(조자시, 전통 명리학 관점).
// docs/SAJU_RULES.md 참고. lunar-javascript의 EightChar.setSect(1)에 대응한다.
const DAY_SECT: 1 | 2 = 1;

// 출생시간을 모를 때 연/월주 계산(절기 경계) 시 가정하는 시각.
const UNKNOWN_TIME_ASSUMED_HOUR = 12;
const UNKNOWN_TIME_ASSUMED_MINUTE = 0;

export class SajuInputError extends Error {}

function parseBirthDate(birthDate: string): { year: number; month: number; day: number } {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(birthDate);
  if (!match) {
    throw new SajuInputError(`birthDate 형식이 올바르지 않습니다: ${birthDate}`);
  }
  return { year: Number(match[1]), month: Number(match[2]), day: Number(match[3]) };
}

function parseBirthTime(birthTime: string): { hour: number; minute: number } {
  const match = /^(\d{2}):(\d{2})$/.exec(birthTime);
  if (!match) {
    throw new SajuInputError(`birthTime 형식이 올바르지 않습니다: ${birthTime}`);
  }
  const hour = Number(match[1]);
  const minute = Number(match[2]);
  if (hour < 0 || hour > 23 || minute < 0 || minute > 59) {
    throw new SajuInputError(`birthTime 값이 올바르지 않습니다: ${birthTime}`);
  }
  return { hour, minute };
}

function buildLunar(input: SajuInput, hour: number, minute: number): Lunar {
  const { year, month, day } = parseBirthDate(input.birthDate);

  if (input.calendarType === "SOLAR") {
    return Solar.fromYmdHms(year, month, day, hour, minute, 0).getLunar();
  }

  const lunarMonth = input.isLeapMonth ? -month : month;
  return Lunar.fromYmdHms(year, lunarMonth, day, hour, minute, 0);
}

/** ganSipsinHanja가 null이면 일주 자신(일간)을 뜻하며 "일간"으로 표기한다. */
function buildPillar(
  ganHanja: string,
  zhiHanja: string,
  ganSipsinHanja: string | null,
  zhiSipsinHanja: string[],
): Pillar {
  return {
    ganZhi: `${ganToHangul(ganHanja)}${zhiToHangul(zhiHanja)}`,
    gan: ganToHangul(ganHanja),
    zhi: zhiToHangul(zhiHanja),
    ganHanja,
    zhiHanja,
    ganOhaeng: ganOhaeng(ganHanja),
    zhiOhaeng: zhiOhaeng(zhiHanja),
    ganSipsin: ganSipsinHanja ? sipsinToHangul(ganSipsinHanja) : "일간",
    zhiSipsin: zhiSipsinHanja.map(sipsinToHangul),
    animal: zhiToAnimal(zhiHanja),
  };
}

function zhiToAnimal(zhiHanja: string): string {
  const entry = JIJI_MAP[zhiHanja];
  if (!entry) throw new Error(`알 수 없는 지지 한자: ${zhiHanja}`);
  return entry.animal;
}

function emptyOhaengDistribution(): OhaengDistribution {
  return { 목: 0, 화: 0, 토: 0, 금: 0, 수: 0 };
}

function addOhaeng(dist: OhaengDistribution, pillar: Pillar) {
  dist[pillar.ganOhaeng] += 1;
  dist[pillar.zhiOhaeng] += 1;
}

export function calculateSaju(input: SajuInput): SajuCalculationResult {
  const assumedNoon = input.isTimeUnknown;
  const { hour, minute } = input.isTimeUnknown
    ? { hour: UNKNOWN_TIME_ASSUMED_HOUR, minute: UNKNOWN_TIME_ASSUMED_MINUTE }
    : parseBirthTime(input.birthTime ?? "");

  const lunar = buildLunar(input, hour, minute);
  const solar = lunar.getSolar();

  const eightChar = lunar.getEightChar();
  eightChar.setSect(DAY_SECT);

  const yearPillar = buildPillar(
    eightChar.getYearGan(),
    eightChar.getYearZhi(),
    eightChar.getYearShiShenGan(),
    eightChar.getYearShiShenZhi(),
  );

  const monthPillar = buildPillar(
    eightChar.getMonthGan(),
    eightChar.getMonthZhi(),
    eightChar.getMonthShiShenGan(),
    eightChar.getMonthShiShenZhi(),
  );

  const dayPillar = buildPillar(
    eightChar.getDayGan(),
    eightChar.getDayZhi(),
    null, // 일간 자신은 십신이 없다 ("일간")
    eightChar.getDayShiShenZhi(),
  );

  const timePillar = input.isTimeUnknown
    ? null
    : buildPillar(
        eightChar.getTimeGan(),
        eightChar.getTimeZhi(),
        eightChar.getTimeShiShenGan(),
        eightChar.getTimeShiShenZhi(),
      );

  const ohaengDistribution = emptyOhaengDistribution();
  addOhaeng(ohaengDistribution, yearPillar);
  addOhaeng(ohaengDistribution, monthPillar);
  addOhaeng(ohaengDistribution, dayPillar);
  if (timePillar) addOhaeng(ohaengDistribution, timePillar);

  return {
    engineVersion: SAJU_ENGINE_VERSION,
    input,
    resolvedSolar: {
      year: solar.getYear(),
      month: solar.getMonth(),
      day: solar.getDay(),
      hour: solar.getHour(),
      minute: solar.getMinute(),
    },
    pillars: {
      year: yearPillar,
      month: monthPillar,
      day: dayPillar,
      time: timePillar,
    },
    dayMaster: {
      gan: dayPillar.gan,
      ohaeng: dayPillar.ganOhaeng,
    },
    ohaengDistribution,
    meta: {
      isTimeUnknown: input.isTimeUnknown,
      assumedNoonForUnknownTime: assumedNoon,
      daySect: DAY_SECT,
    },
  };
}

export interface YearGanZhi {
  ganZhi: string; // 한글, 예: "병오"
  gan: string;
  zhi: string;
  ganOhaeng: Ohaeng;
  zhiOhaeng: Ohaeng;
  animal: string;
}

/**
 * 주어진 양력 연도의 세운(年柱, 그 해의 연간지)을 구한다. 절기(입춘) 기준 연도 경계와
 * 어긋나지 않도록, 연도 한가운데(7월 1일 정오)를 기준 시각으로 사용한다 — 입춘은 2월
 * 초순이므로 7월 1일은 어떤 해에도 그 해의 연주 구간 한가운데에 안전하게 위치한다.
 * 연간 운세(무료 간단 코멘트, 유료 연도별 운세)에서 "올해/특정 연도의 오행" 산출에 쓰인다.
 *
 * 주의: 이 값은 특정 개인의 일간과 무관한, 그 해 자체의 간지다. 십신은 일간(개인)이
 * 있어야 의미가 성립하므로 여기서는 계산하지 않는다.
 */
export function getYearPillar(year: number): YearGanZhi {
  const solar = Solar.fromYmdHms(year, 7, 1, 12, 0, 0);
  const eightChar = solar.getLunar().getEightChar();
  const ganHanja = eightChar.getYearGan();
  const zhiHanja = eightChar.getYearZhi();
  return {
    ganZhi: `${ganToHangul(ganHanja)}${zhiToHangul(zhiHanja)}`,
    gan: ganToHangul(ganHanja),
    zhi: zhiToHangul(zhiHanja),
    ganOhaeng: ganOhaeng(ganHanja),
    zhiOhaeng: zhiOhaeng(zhiHanja),
    animal: zhiToAnimal(zhiHanja),
  };
}

export interface MonthGanZhi extends YearGanZhi {
  month: number; // 1~12, 양력 월 기준
}

/**
 * 주어진 양력 연도의 1~12월 월주(月柱)를 근사적으로 구한다. 각 월의 15일 정오를
 * 기준 시각으로 사용한다 — 절기 절입일은 보통 매월 5~8일경이므로, 15일은 그 달의
 * 절기 구간 안쪽에 안전하게 위치해 절입 경계와 겹칠 위험이 낮다.
 *
 * 주의: 이는 "그 달 중순 기준 월주"의 근사값이며, 월별 운세(유료 리포트의 보조 참고
 * 자료)에만 사용한다. 특정 날짜의 정확한 월주가 필요한 경우(예: 실제 생년월일 계산)에는
 * 반드시 calculateSaju()를 사용해야 한다.
 */
export function getMonthPillars(year: number): MonthGanZhi[] {
  const months: MonthGanZhi[] = [];
  for (let month = 1; month <= 12; month++) {
    const solar = Solar.fromYmdHms(year, month, 15, 12, 0, 0);
    const eightChar = solar.getLunar().getEightChar();
    const ganHanja = eightChar.getMonthGan();
    const zhiHanja = eightChar.getMonthZhi();
    months.push({
      month,
      ganZhi: `${ganToHangul(ganHanja)}${zhiToHangul(zhiHanja)}`,
      gan: ganToHangul(ganHanja),
      zhi: zhiToHangul(zhiHanja),
      ganOhaeng: ganOhaeng(ganHanja),
      zhiOhaeng: zhiOhaeng(zhiHanja),
      animal: zhiToAnimal(zhiHanja),
    });
  }
  return months;
}
